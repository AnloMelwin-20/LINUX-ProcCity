"""
Mock process and system telemetry generator for --mock mode (e.g. on Windows).
Simulates realistic Linux processes, CPU spikes, memory leaks, spawning, and termination.
"""

import random
import time
from typing import Dict, Any, List


class MockDataGenerator:
    def __init__(self):
        self._tick = 0
        self._next_pid = 1000
        self._procs: Dict[int, Dict[str, Any]] = {}
        self._init_base_processes()

    def _add_proc(
        self,
        pid: int,
        ppid: int,
        name: str,
        cmdline: str,
        user: str,
        state: str = "S",
        rss_mb: float = 40.0,
        cpu: float = 1.0,
        threads: int = 1,
        fds: int = 12,
        nice: int = 0,
    ):
        self._procs[pid] = {
            "pid": pid,
            "ppid": ppid,
            "name": name,
            "cmdline": cmdline,
            "user": user,
            "state": state,
            "nice": nice,
            "priority": 20 + nice,
            "cpu_percent": cpu,
            "rss_mb": rss_mb,
            "vms_mb": round(rss_mb * 2.4, 2),
            "threads": threads,
            "fds": fds,
            "voluntary_ctxt": random.randint(100, 5000),
            "nonvoluntary_ctxt": random.randint(5, 300),
            "read_bytes": random.randint(10000, 5000000),
            "write_bytes": random.randint(1000, 1000000),
            "start_time": int(time.time()) - random.randint(60, 3600),
        }

    def _init_base_processes(self):
        # System / Kernel
        self._add_proc(1, 0, "systemd", "/sbin/init splash", "root", "S", 18.5, 0.2, 1, 45)
        self._add_proc(2, 0, "kthreadd", "[kthreadd]", "root", "S", 0.5, 0.0, 1, 0)
        self._add_proc(14, 2, "ksoftirqd/0", "[ksoftirqd/0]", "root", "S", 0.2, 0.1, 1, 0)
        self._add_proc(112, 1, "systemd-journald", "/lib/systemd/systemd-journald", "root", "S", 48.0, 0.4, 2, 38)
        self._add_proc(215, 1, "systemd-udevd", "/lib/systemd/systemd-udevd", "root", "S", 14.0, 0.1, 1, 20)
        self._add_proc(340, 1, "dbus-daemon", "/usr/bin/dbus-daemon --system", "messagebus", "S", 8.2, 0.3, 1, 32)
        self._add_proc(410, 1, "NetworkManager", "/usr/sbin/NetworkManager --no-daemon", "root", "S", 24.0, 0.2, 3, 28)

        # Daemons / Data-center
        self._add_proc(520, 1, "nginx", "nginx: master process /usr/sbin/nginx", "root", "S", 16.0, 0.5, 1, 18)
        self._add_proc(521, 520, "nginx", "nginx: worker process", "www-data", "S", 32.0, 3.2, 4, 64)
        self._add_proc(545, 1, "postgres", "/usr/lib/postgresql/16/bin/postgres -D /var/lib/postgresql", "postgres", "S", 145.0, 2.5, 6, 48)
        self._add_proc(546, 545, "postgres", "postgres: checkpointer", "postgres", "S", 64.0, 0.4, 1, 22)
        self._add_proc(580, 1, "redis-server", "/usr/bin/redis-server 127.0.0.1:6379", "redis", "S", 58.0, 1.8, 4, 26)

        # Desktop / GUI
        self._add_proc(710, 1, "gnome-shell", "/usr/bin/gnome-shell", "student", "S", 310.0, 4.5, 14, 95)
        self._add_proc(750, 710, "gnome-terminal", "/usr/libexec/gnome-terminal-server", "student", "S", 52.0, 0.6, 5, 34)
        self._add_proc(755, 750, "bash", "/bin/bash", "student", "S", 8.5, 0.1, 1, 8)
        self._add_proc(790, 710, "code", "/usr/share/code/code --no-sandbox", "student", "S", 420.0, 6.2, 22, 120)
        self._add_proc(795, 790, "node", "/usr/share/code/code --type=extensionHost", "student", "S", 185.0, 2.4, 11, 55)

        # Firefox + content processes
        self._add_proc(820, 710, "firefox", "/usr/lib/firefox/firefox", "student", "S", 540.0, 8.5, 38, 160)
        for i in range(4):
            self._add_proc(821 + i, 820, "firefox", "/usr/lib/firefox/firefox -contentproc", "student", "S", 180.0 + i * 35, 3.0 + i, 12, 42)

        # Python / Java / User apps
        self._add_proc(900, 755, "python3", "python3 worker_pipeline.py", "student", "R", 95.0, 18.0, 6, 28)
        self._add_proc(910, 755, "java", "java -Xmx512m -jar simulator.jar", "student", "S", 280.0, 5.5, 18, 65)

        # Some generic background processes
        generic_names = ["cron", "rsyslogd", "cupsd", "pulseaudio", "gvfsd", "tracker-miner", "snapd", "dockerd"]
        for idx, gname in enumerate(generic_names):
            self._add_proc(930 + idx, 1, gname, f"/usr/bin/{gname}", "root" if idx < 3 else "student", "S", 18.0 + idx * 7, 0.5, 2, 14)

    def sample(self) -> Dict[str, Any]:
        self._tick += 1

        # Normal jitter
        for pid, p in list(self._procs.items()):
            if p["state"] == "Z":
                p["cpu_percent"] = 0.0
                continue
            if p["state"] == "T":
                p["cpu_percent"] = 0.0
                continue

            jitter = random.uniform(-1.2, 1.5)
            p["cpu_percent"] = round(max(0.0, min(100.0, p["cpu_percent"] + jitter)), 2)
            p["rss_mb"] = round(max(0.2, p["rss_mb"] + random.uniform(-0.5, 0.6)), 2)
            p["voluntary_ctxt"] += random.randint(1, 30)
            p["read_bytes"] += random.randint(0, 4096)

        # Simulate a memory leak on PID 900 (python3)
        if 900 in self._procs:
            self._procs[900]["rss_mb"] = round(self._procs[900]["rss_mb"] + 2.2, 2)
            if self._procs[900]["rss_mb"] > 900:
                self._procs[900]["rss_mb"] = 95.0

        # Simulate periodic CPU spike on PID 910 (java)
        if 910 in self._procs:
            if 15 <= (self._tick % 35) <= 23:
                self._procs[910]["cpu_percent"] = round(random.uniform(86.0, 98.0), 2)
                self._procs[910]["state"] = "R"
            else:
                self._procs[910]["cpu_percent"] = round(random.uniform(3.0, 8.0), 2)
                self._procs[910]["state"] = "S"

        # Spawn a short-lived process every 6 ticks
        if self._tick % 6 == 0:
            pid = self._next_pid
            self._next_pid += 1
            self._add_proc(pid, 755, "gcc", "gcc -O2 main.c -o main", "student", "R", 42.0, 25.0, 2, 15)

        # Terminate old short-lived processes
        for pid in list(self._procs.keys()):
            if pid >= 1000 and random.random() < 0.25:
                del self._procs[pid]

        # Occasional zombie
        if self._tick == 10 and 935 in self._procs:
            self._procs[935]["state"] = "Z"

        total_cpu = round(min(100.0, sum(p["cpu_percent"] for p in self._procs.values()) / 4.0), 2)
        per_core = [round(max(0.0, min(100.0, total_cpu + random.uniform(-8, 8))), 2) for _ in range(4)]
        mem_used = round(sum(p["rss_mb"] for p in self._procs.values()), 1)
        mem_total = 8192.0

        # Return a deep-enough copy so anomaly/actions don't mutate unexpectedly
        procs_copy = {pid: dict(p) for pid, p in self._procs.items()}
        sys_stats = {
            "cpu_percent": total_cpu,
            "per_core_cpu": per_core,
            "mem_total_mb": mem_total,
            "mem_used_mb": mem_used,
            "mem_percent": round((mem_used / mem_total) * 100.0, 1),
            "swap_total_mb": 2048.0,
            "swap_used_mb": 124.0,
            "swap_percent": 6.1,
            "load_avg": [round(total_cpu / 25.0, 2), round(total_cpu / 30.0, 2), round(total_cpu / 35.0, 2)],
            "process_count": len(procs_copy),
        }
        return {"processes": procs_copy, "system": sys_stats}
