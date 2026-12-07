"""
Explainable process anomaly detection engine.

Combines rolling-window statistics (EWMA + Z-score) with deterministic
OS rule-based checks (sustained CPU, linear-regression memory leak,
fork bursts, zombies, thread/FD exhaustion, and prolonged D-state).
"""

import math
from collections import deque
from typing import Dict, Any, List


def _linear_slope(values: List[float]) -> float:
    """Compute ordinary least squares slope over equally spaced samples."""
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2.0
    y_mean = sum(values) / n
    num = sum((i - x_mean) * (y - y_mean) for i, y in enumerate(values))
    den = sum((i - x_mean) ** 2 for i in range(n))
    return num / den if den > 0 else 0.0


class AnomalyDetector:
    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.window_size = int(cfg.get("window_size", 20))
        self.alpha = float(cfg.get("ewma_alpha", 0.3))
        self.z_thresh = float(cfg.get("zscore_threshold", 2.8))

        self.cpu_high = float(cfg.get("cpu_high_percent", 80.0))
        self.cpu_sustained = int(cfg.get("cpu_sustained_samples", 5))

        self.mem_leak_min = int(cfg.get("mem_leak_min_samples", 10))
        self.mem_leak_slope = float(cfg.get("mem_leak_slope_mb", 0.5))
        self.mem_high_mb = float(cfg.get("mem_high_mb", 1024.0))

        self.fork_burst_count = int(cfg.get("fork_burst_count", 8))
        self.max_threads = int(cfg.get("max_threads_warn", 64))
        self.max_fds = int(cfg.get("max_fds_warn", 256))
        self.d_state_samples = int(cfg.get("d_state_samples", 5))

        # Per-PID rolling histories
        self._cpu_hist: Dict[int, deque] = {}
        self._mem_hist: Dict[int, deque] = {}
        self._cpu_ewma: Dict[int, float] = {}
        self._mem_ewma: Dict[int, float] = {}
        self._d_streak: Dict[int, int] = {}

    def _update_ewma(self, store: Dict[int, float], pid: int, val: float) -> float:
        if pid not in store:
            store[pid] = val
        else:
            store[pid] = self.alpha * val + (1.0 - self.alpha) * store[pid]
        return store[pid]

    def _zscore(self, hist: deque, val: float) -> float:
        if len(hist) < 5:
            return 0.0
        mean = sum(hist) / len(hist)
        var = sum((x - mean) ** 2 for x in hist) / len(hist)
        std = math.sqrt(var)
        if std < 1e-6:
            return 0.0
        return (val - mean) / std

    def evaluate(
        self,
        processes: Dict[int, Dict[str, Any]],
        new_pids: List[int],
    ) -> List[Dict[str, Any]]:
        anomalies: List[Dict[str, Any]] = []
        active_pids = set(processes.keys())

        # Clean up dead PIDs
        for store in (self._cpu_hist, self._mem_hist, self._cpu_ewma, self._mem_ewma, self._d_streak):
            for dead in [p for p in store if p not in active_pids]:
                del store[dead]

        # 1. System-wide fork burst check
        if len(new_pids) >= self.fork_burst_count:
            anomalies.append({
                "pid": new_pids[0],
                "name": processes[new_pids[0]]["name"] if new_pids[0] in processes else "system",
                "type": "fork_burst",
                "severity": "high",
                "score": round(len(new_pids) / self.fork_burst_count, 2),
                "reason": f"Fork burst: {len(new_pids)} new processes spawned in 1 second",
            })

        # 2. Per-process checks
        for pid, p in processes.items():
            cpu = p["cpu_percent"]
            rss = p["rss_mb"]

            cpu_q = self._cpu_hist.setdefault(pid, deque(maxlen=self.window_size))
            mem_q = self._mem_hist.setdefault(pid, deque(maxlen=self.window_size))

            z_cpu = self._zscore(cpu_q, cpu)
            z_mem = self._zscore(mem_q, rss)

            cpu_q.append(cpu)
            mem_q.append(rss)

            self._update_ewma(self._cpu_ewma, pid, cpu)
            self._update_ewma(self._mem_ewma, pid, rss)

            # Statistical CPU spike
            if z_cpu >= self.z_thresh and cpu > 25.0:
                anomalies.append({
                    "pid": pid,
                    "name": p["name"],
                    "type": "cpu_spike",
                    "severity": "medium" if cpu < self.cpu_high else "high",
                    "score": round(z_cpu, 2),
                    "reason": f"CPU spike to {cpu:.1f}% (z-score {z_cpu:.1f}, EWMA {self._cpu_ewma[pid]:.1f}%)",
                })

            # Sustained high CPU
            if len(cpu_q) >= self.cpu_sustained:
                recent = list(cpu_q)[-self.cpu_sustained :]
                if all(v >= self.cpu_high for v in recent):
                    anomalies.append({
                        "pid": pid,
                        "name": p["name"],
                        "type": "sustained_cpu",
                        "severity": "high",
                        "score": round(sum(recent) / len(recent) / 10.0, 2),
                        "reason": f"Sustained CPU >= {self.cpu_high}% for {self.cpu_sustained}s (avg {sum(recent)/len(recent):.1f}%)",
                    })

            # Memory leak (linear regression slope)
            if len(mem_q) >= self.mem_leak_min:
                slope = _linear_slope(list(mem_q))
                if slope >= self.mem_leak_slope:
                    anomalies.append({
                        "pid": pid,
                        "name": p["name"],
                        "type": "memory_leak",
                        "severity": "high" if rss > self.mem_high_mb else "medium",
                        "score": round(slope, 2),
                        "reason": f"Memory growing steadily at +{slope:.2f} MB/s (now {rss:.1f} MB)",
                    })
            elif z_mem >= self.z_thresh and rss > 100.0:
                anomalies.append({
                    "pid": pid,
                    "name": p["name"],
                    "type": "memory_spike",
                    "severity": "low",
                    "score": round(z_mem, 2),
                    "reason": f"Sudden memory jump to {rss:.1f} MB (z-score {z_mem:.1f})",
                })

            # Zombie process
            if p["state"] == "Z":
                anomalies.append({
                    "pid": pid,
                    "name": p["name"],
                    "type": "zombie_process",
                    "severity": "medium",
                    "score": 5.0,
                    "reason": f"Process is in Zombie (Z) state, waiting for parent PID {p['ppid']} to reap it",
                })

            # Uninterruptible sleep (D state)
            if p["state"] == "D":
                self._d_streak[pid] = self._d_streak.get(pid, 0) + 1
                if self._d_streak[pid] >= self.d_state_samples:
                    anomalies.append({
                        "pid": pid,
                        "name": p["name"],
                        "type": "d_state_hang",
                        "severity": "high",
                        "score": float(self._d_streak[pid]),
                        "reason": f"Stuck in uninterruptible I/O sleep (D) for {self._d_streak[pid]}s",
                    })
            else:
                self._d_streak[pid] = 0

            # Excessive threads
            if p["threads"] >= self.max_threads:
                anomalies.append({
                    "pid": pid,
                    "name": p["name"],
                    "type": "thread_explosion",
                    "severity": "medium",
                    "score": round(p["threads"] / self.max_threads, 2),
                    "reason": f"High thread count: {p['threads']} threads (limit {self.max_threads})",
                })

            # Excessive open FDs
            if p["fds"] >= self.max_fds:
                anomalies.append({
                    "pid": pid,
                    "name": p["name"],
                    "type": "fd_leak",
                    "severity": "medium",
                    "score": round(p["fds"] / self.max_fds, 2),
                    "reason": f"High open file descriptors: {p['fds']} FDs (limit {self.max_fds})",
                })

        return anomalies
