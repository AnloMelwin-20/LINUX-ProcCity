# ProcCity

Interactive 3D visualization and anomaly detection of Linux process behavior.
Each running process is rendered as a building in a 3D city using Three.js, driven by live telemetry read directly from `/proc`.

## How It Uses OS Concepts

- **procfs (`/proc`)**: Reads `/proc/[pid]/stat`, `status`, `statm`, `io`, `fd`, and `cmdline`, plus `/proc/stat`, `/proc/meminfo`, and `/proc/loadavg` every 1 second.
- **CPU Accounting**: Computes per-process CPU percentage from `utime + stime` clock tick deltas divided by `os.sysconf("SC_CLK_TCK")` and elapsed wall time.
- **Process States**: Distinguishes `R` (running), `S` (sleeping), `D` (uninterruptible I/O wait), `Z` (zombie), and `T` (stopped).
- **Signals & Scheduling**: Supports sending `SIGTERM`, `SIGKILL`, `SIGSTOP`, `SIGCONT`, and `renice` from the UI with safety guards for PID 1, kernel threads, and the collector itself.

## Folder Structure

```
proccity/
  collector/       Python backend (proc_reader, system_stats, anomaly, actions, db, server, mock_data)
  frontend/        Plain HTML/CSS/JS + Three.js 3D city
  scripts/         Safe, bounded scripts to trigger anomalies during demos
  docs/EXPLAIN.md  Architecture, /proc reference, and viva Q&A
  config.yaml      Thresholds and server settings
  requirements.txt Pinned Python dependencies
```

## Installation & Running

### Windows (Development / Mock Mode)

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m collector.server --mock
```

Open `http://localhost:8000` in your browser.

### Ubuntu 22.04 / 24.04 (Live Kernel Mode)

```bash
sudo apt update
sudo apt install -y python3-venv python3-pip stress-ng
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
sudo .venv/bin/python -m collector.server
```

Open `http://localhost:8000` in Firefox inside the VM.
(`sudo` is optional; running as root lets the collector read `/proc/[pid]/io` and `/proc/[pid]/fd` for all users' processes and send signals to them.)

## Demo Stress Commands

Run any of the bounded scripts in `scripts/` in a separate terminal:

```bash
python3 scripts/cpu_burner.py
python3 scripts/mem_leaker.py
python3 scripts/zombie_maker.py
python3 scripts/thread_bomber.py
python3 scripts/fd_leaker.py
```

Or with `stress-ng`:

```bash
stress-ng --cpu 2 --timeout 15s
stress-ng --vm 1 --vm-bytes 256M --timeout 15s
```
