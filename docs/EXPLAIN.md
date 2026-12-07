# ProcCity Architecture & Viva Guide

## 1. Architecture & Data Flow

1. **Telemetry Collection (`collector/proc_reader.py`, `collector/system_stats.py`)**:
   Every 1 second, the collector scans numeric directories in `/proc`, parses kernel files, and computes CPU% and memory in MB. On Windows, `--mock` swaps this for `MockDataGenerator`.
2. **Event & Anomaly Engine (`collector/anomaly.py`)**:
   Compares current PIDs with the previous sample to emit `created` and `terminated` events. Evaluates each process against statistical (EWMA + Z-score) and rule-based checks.
3. **Persistence (`collector/db.py`)**:
   Logs anomalies, process lifecycle events, and user-triggered control actions to `proccity.db` (SQLite).
4. **Streaming & Control (`collector/server.py`, `collector/actions.py`)**:
   FastAPI serves the static frontend and streams JSON snapshots over `/ws`. Control requests (`POST /api/action`) are validated against safety rules before calling `os.kill` or `psutil.Process.nice`.
5. **3D Visualization (`frontend/js/*.js`)**:
   Three.js renders each process as a building in one of four districts, with height = RSS, width = threads, window glow = CPU%, and pulsing beacons for anomalies.

## 2. `/proc` Fields Used

- `/proc/[pid]/stat`: `comm` (name), `state`, `ppid`, `utime`, `stime`, `priority`, `nice`, `num_threads`, `starttime`.
- `/proc/[pid]/status`: `Uid`, `voluntary_ctxt_switches`, `nonvoluntary_ctxt_switches`.
- `/proc/[pid]/statm`: total program size (VMS pages) and resident set size (RSS pages), multiplied by `SC_PAGE_SIZE`.
- `/proc/[pid]/io`: `read_bytes` and `write_bytes`.
- `/proc/[pid]/fd`: directory entry count gives open file descriptors.
- `/proc/[pid]/cmdline`: null-byte-separated argument list.

## 3. Anomaly Detection Algorithms

- **EWMA & Z-Score**: Maintains a rolling window (default 20 samples) of CPU% and RSS per PID. If a new value exceeds `mean + 2.8 * std`, it flags a spike.
- **Sustained CPU**: Flags if CPU% stays above `cpu_high_percent` (80%) for `cpu_sustained_samples` (5s).
- **Memory Leak (Linear Regression)**: Fits an ordinary least squares line over the last `mem_leak_min_samples` (10s) of RSS. A slope >= `0.5 MB/s` flags a leak.
- **Rule Checks**: Fork burst (>= 8 new PIDs in 1s), Zombie (`Z`), prolonged `D` state (>= 5s), thread count >= 64, open FDs >= 256.

## 4. 15 Likely Viva Questions & Short Answers

1. **Why read `/proc` directly instead of only calling `psutil`?**
   To demonstrate direct interaction with the Linux kernel's `procfs` virtual filesystem and understand how tools like `top` and `htop` actually work.
2. **How do you calculate CPU% from `/proc/[pid]/stat`?**
   Take `utime + stime` (in clock ticks), subtract the previous sample's total, divide by `os.sysconf("SC_CLK_TCK")` to get CPU seconds, then divide by elapsed wall-clock seconds and multiply by 100.
3. **Why can a process's CPU% exceed 100% on a multi-core machine?**
   Because `utime + stime` sums CPU time across all threads/cores used by that process.
4. **What is the difference between RSS and VMS?**
   RSS (Resident Set Size) is physical RAM currently occupied by the process; VMS (Virtual Memory Size) is the total virtual address space mapped, including swapped-out or unallocated pages.
5. **What is a Zombie (`Z`) process and why can't `SIGKILL` remove it?**
   A zombie has already terminated, so it has no running code to receive a signal. Its entry remains in the process table until its parent calls `wait()` to read its exit status.
6. **What is `D` state (uninterruptible sleep)?**
   A process waiting on hardware/disk I/O that cannot be interrupted by signals until the kernel I/O completes.
7. **Why do you protect PID 1 and kernel threads from control actions?**
   Killing PID 1 (`systemd`) panics or halts the system; kernel threads (`ppid == 2`) run in kernel space and cannot/should not be killed from user space.
8. **What is the difference between `SIGTERM` and `SIGKILL`?**
   `SIGTERM` (15) asks the process to clean up and exit gracefully (can be caught/ignored). `SIGKILL` (9) immediately terminates the process at the kernel level and cannot be caught.
9. **What happens visually and in the OS when you send `SIGSTOP`?**
   The kernel pauses scheduling the process (state becomes `T`), CPU% drops to 0, and in ProcCity the building's lights turn off. `SIGCONT` resumes it.
10. **How does `renice` affect scheduling?**
    It adjusts the static nice value (-20 highest priority to +19 lowest priority), which changes the process's weight in the Linux Completely Fair Scheduler (CFS).
11. **Why use linear regression for memory leaks instead of a simple threshold?**
    A legitimate app (like Firefox) may use 500 MB steadily without leaking. Linear regression detects *continuous upward growth* over time regardless of baseline size.
12. **How does EWMA + Z-score work?**
    EWMA tracks the recent trend with exponential decay, while Z-score measures how many standard deviations the current sample is from the rolling mean.
13. **Why does `/proc/[pid]/io` sometimes return 0 or PermissionError?**
    For security, Linux restricts reading another user's `/proc/[pid]/io` and `/proc/[pid]/fd` unless the collector runs as root (`sudo`).
14. **How do you keep Three.js at 60 FPS with 300+ buildings?**
    Window textures are generated once on offscreen canvases and cached by archetype+color, and geometry updates only scale/material properties rather than rebuilding meshes every frame.
15. **What is stored in SQLite?**
    Historical anomalies, process creation/termination events, and all control actions (with timestamp, PID, action, and result) for auditing.
