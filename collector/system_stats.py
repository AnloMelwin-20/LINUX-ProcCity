"""
System-wide telemetry reader from /proc/stat, /proc/meminfo, and /proc/loadavg.
"""

from typing import Dict, Any, List, Tuple


class SystemStatsReader:
    def __init__(self):
        # cpu_label -> (idle_ticks, total_ticks)
        self._prev_cpu: Dict[str, Tuple[int, int]] = {}

    def _read_cpu(self) -> Tuple[float, List[float]]:
        total_pct = 0.0
        per_core: List[float] = []
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                for line in f:
                    if not line.startswith("cpu"):
                        continue
                    parts = line.split()
                    label = parts[0]
                    vals = [int(x) for x in parts[1:]]
                    idle = vals[3] + (vals[4] if len(vals) > 4 else 0)  # idle + iowait
                    total = sum(vals)

                    pct = 0.0
                    if label in self._prev_cpu:
                        prev_idle, prev_total = self._prev_cpu[label]
                        d_total = total - prev_total
                        d_idle = idle - prev_idle
                        if d_total > 0:
                            pct = ((d_total - d_idle) / d_total) * 100.0
                    self._prev_cpu[label] = (idle, total)

                    if label == "cpu":
                        total_pct = round(pct, 2)
                    else:
                        per_core.append(round(pct, 2))
        except OSError:
            pass
        return total_pct, per_core

    def _read_meminfo(self) -> Dict[str, float]:
        info = {}
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    parts = line.split(":")
                    if len(parts) < 2:
                        continue
                    key = parts[0].strip()
                    val_kb = int(parts[1].strip().split()[0])
                    info[key] = val_kb / 1024.0  # MB
        except OSError:
            pass

        mem_total = info.get("MemTotal", 1.0)
        mem_avail = info.get("MemAvailable", info.get("MemFree", 0.0))
        mem_used = max(0.0, mem_total - mem_avail)

        swap_total = info.get("SwapTotal", 0.0)
        swap_free = info.get("SwapFree", 0.0)
        swap_used = max(0.0, swap_total - swap_free)

        return {
            "mem_total_mb": round(mem_total, 1),
            "mem_used_mb": round(mem_used, 1),
            "mem_percent": round((mem_used / mem_total) * 100.0, 1) if mem_total > 0 else 0.0,
            "swap_total_mb": round(swap_total, 1),
            "swap_used_mb": round(swap_used, 1),
            "swap_percent": round((swap_used / swap_total) * 100.0, 1) if swap_total > 0 else 0.0,
        }

    def _read_loadavg(self) -> List[float]:
        try:
            with open("/proc/loadavg", "r", encoding="utf-8") as f:
                parts = f.read().split()
                return [float(parts[0]), float(parts[1]), float(parts[2])]
        except (OSError, IndexError, ValueError):
            return [0.0, 0.0, 0.0]

    def sample(self, process_count: int) -> Dict[str, Any]:
        cpu_total, per_core = self._read_cpu()
        mem = self._read_meminfo()
        load = self._read_loadavg()
        return {
            "cpu_percent": cpu_total,
            "per_core_cpu": per_core,
            "load_avg": load,
            "process_count": process_count,
            **mem,
        }
