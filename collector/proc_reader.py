"""
Direct /proc/[pid] reader for Linux process telemetry.

Reads stat, status, statm, io, fd, and cmdline directly from procfs.
Uses psutil only as a helper for username resolution caching.
"""

import os
try:
    import pwd
except ImportError:
    pwd = None
import time
from typing import Dict, Any, Optional, Tuple


class ProcReader:
    def __init__(self):
        # Clock ticks per second (usually 100 on Linux)
        self.clk_tck = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
        self.page_size = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
        # Previous (utime + stime, timestamp) per PID for CPU % delta
        self._prev_cpu: Dict[int, Tuple[int, float]] = {}
        self._uid_cache: Dict[int, str] = {}

    def _uid_to_name(self, uid: int) -> str:
        if uid in self._uid_cache:
            return self._uid_cache[uid]
        try:
            name = pwd.getpwuid(uid).pw_name
        except KeyError:
            name = str(uid)
        self._uid_cache[uid] = name
        return name

    def _read_text(self, path: str) -> Optional[str]:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        except (FileNotFoundError, PermissionError, ProcessLookupError, OSError):
            return None

    def _parse_stat(self, pid: int) -> Optional[Dict[str, Any]]:
        raw = self._read_text(f"/proc/{pid}/stat")
        if not raw:
            return None

        # Process name in /proc/[pid]/stat is enclosed in parentheses and may contain spaces
        lparen = raw.find("(")
        rparen = raw.rfind(")")
        if lparen == -1 or rparen == -1:
            return None

        name = raw[lparen + 1 : rparen]
        rest = raw[rparen + 2 :].split()
        if len(rest) < 20:
            return None

        # Indices in `rest` start at field 3 (state) = index 0
        state = rest[0]
        ppid = int(rest[1])
        utime = int(rest[11])       # field 14
        stime = int(rest[12])       # field 15
        priority = int(rest[15])    # field 18
        nice = int(rest[16])        # field 19
        num_threads = int(rest[17]) # field 20
        starttime = int(rest[19])   # field 22

        return {
            "name": name,
            "state": state,
            "ppid": ppid,
            "utime": utime,
            "stime": stime,
            "priority": priority,
            "nice": nice,
            "num_threads": num_threads,
            "starttime": starttime,
        }

    def _parse_status(self, pid: int) -> Dict[str, Any]:
        raw = self._read_text(f"/proc/{pid}/status")
        info = {
            "uid": 0,
            "voluntary_ctxt_switches": 0,
            "nonvoluntary_ctxt_switches": 0,
        }
        if not raw:
            return info

        for line in raw.splitlines():
            if line.startswith("Uid:"):
                parts = line.split()
                if len(parts) >= 2:
                    info["uid"] = int(parts[1])
            elif line.startswith("voluntary_ctxt_switches:"):
                info["voluntary_ctxt_switches"] = int(line.split(":")[1].strip())
            elif line.startswith("nonvoluntary_ctxt_switches:"):
                info["nonvoluntary_ctxt_switches"] = int(line.split(":")[1].strip())
        return info

    def _parse_statm(self, pid: int) -> Tuple[int, int]:
        """Returns (rss_bytes, vms_bytes) from /proc/[pid]/statm."""
        raw = self._read_text(f"/proc/{pid}/statm")
        if not raw:
            return 0, 0
        parts = raw.split()
        if len(parts) < 2:
            return 0, 0
        vms_pages = int(parts[0])
        rss_pages = int(parts[1])
        return rss_pages * self.page_size, vms_pages * self.page_size

    def _parse_io(self, pid: int) -> Tuple[int, int]:
        """Returns (read_bytes, write_bytes) from /proc/[pid]/io."""
        raw = self._read_text(f"/proc/{pid}/io")
        if not raw:
            return 0, 0
        r_bytes = 0
        w_bytes = 0
        for line in raw.splitlines():
            if line.startswith("read_bytes:"):
                r_bytes = int(line.split(":")[1].strip())
            elif line.startswith("write_bytes:"):
                w_bytes = int(line.split(":")[1].strip())
        return r_bytes, w_bytes

    def _count_fds(self, pid: int) -> int:
        try:
            return len(os.listdir(f"/proc/{pid}/fd"))
        except (FileNotFoundError, PermissionError, ProcessLookupError, OSError):
            return 0

    def _read_cmdline(self, pid: int, fallback_name: str) -> str:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                raw = f.read()
            if not raw:
                return f"[{fallback_name}]"
            return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()
        except (FileNotFoundError, PermissionError, ProcessLookupError, OSError):
            return f"[{fallback_name}]"

    def sample_all(self) -> Dict[int, Dict[str, Any]]:
        now = time.monotonic()
        processes: Dict[int, Dict[str, Any]] = {}
        seen_pids = set()

        try:
            entries = os.listdir("/proc")
        except OSError:
            return processes

        for entry in entries:
            if not entry.isdigit():
                continue
            pid = int(entry)
            stat = self._parse_stat(pid)
            if not stat:
                continue

            seen_pids.add(pid)
            total_ticks = stat["utime"] + stat["stime"]

            # Compute CPU % from tick delta divided by (elapsed_sec * clk_tck)
            cpu_percent = 0.0
            if pid in self._prev_cpu:
                prev_ticks, prev_time = self._prev_cpu[pid]
                dt = now - prev_time
                if dt > 0:
                    delta_ticks = max(0, total_ticks - prev_ticks)
                    cpu_percent = (delta_ticks / self.clk_tck) / dt * 100.0
            self._prev_cpu[pid] = (total_ticks, now)

            status = self._parse_status(pid)
            rss_bytes, vms_bytes = self._parse_statm(pid)
            read_bytes, write_bytes = self._parse_io(pid)
            fd_count = self._count_fds(pid)
            cmdline = self._read_cmdline(pid, stat["name"])
            user = self._uid_to_name(status["uid"])

            processes[pid] = {
                "pid": pid,
                "ppid": stat["ppid"],
                "name": stat["name"],
                "cmdline": cmdline,
                "user": user,
                "state": stat["state"],
                "nice": stat["nice"],
                "priority": stat["priority"],
                "cpu_percent": round(cpu_percent, 2),
                "rss_mb": round(rss_bytes / (1024 * 1024), 2),
                "vms_mb": round(vms_bytes / (1024 * 1024), 2),
                "threads": stat["num_threads"],
                "fds": fd_count,
                "voluntary_ctxt": status["voluntary_ctxt_switches"],
                "nonvoluntary_ctxt": status["nonvoluntary_ctxt_switches"],
                "read_bytes": read_bytes,
                "write_bytes": write_bytes,
                "start_time": stat["starttime"],
            }

        # Clean up terminated PIDs from CPU delta cache
        for dead_pid in list(self._prev_cpu.keys()):
            if dead_pid not in seen_pids:
                del self._prev_cpu[dead_pid]

        return processes
