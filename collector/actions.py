"""
Process control actions (SIGTERM, SIGKILL, SIGSTOP, SIGCONT, renice)
with safety checks to protect PID 1, kernel threads, and the collector itself.
"""

import os
import signal
from typing import Dict, Any, Optional, Tuple

import psutil


def _is_kernel_thread(proc: Dict[str, Any]) -> bool:
    pid = proc.get("pid", 0)
    ppid = proc.get("ppid", 0)
    cmdline = proc.get("cmdline", "")
    if pid == 2 or ppid == 2:
        return True
    if cmdline.startswith("[") and cmdline.endswith("]"):
        return True
    return False


def execute_action(
    pid: int,
    action: str,
    value: Optional[int],
    processes: Dict[int, Dict[str, Any]],
    mock_mode: bool = False,
) -> Tuple[bool, str]:
    self_pid = os.getpid()

    if pid <= 1:
        return False, "Refused: cannot act on PID 1 (init/systemd) or PID 0."
    if pid == self_pid:
        return False, "Refused: cannot act on the ProcCity collector itself."

    proc = processes.get(pid)
    if not proc:
        return False, f"Process PID {pid} not found."

    if _is_kernel_thread(proc):
        return False, f"Refused: PID {pid} ({proc['name']}) is a kernel thread."

    action = action.upper()

    if mock_mode:
        if action in ("SIGTERM", "SIGKILL"):
            processes.pop(pid, None)
            return True, f"[mock] Sent {action} to PID {pid} ({proc['name']})."
        elif action == "SIGSTOP":
            proc["state"] = "T"
            proc["cpu_percent"] = 0.0
            return True, f"[mock] Paused PID {pid} ({proc['name']}) with SIGSTOP."
        elif action == "SIGCONT":
            proc["state"] = "S"
            return True, f"[mock] Resumed PID {pid} ({proc['name']}) with SIGCONT."
        elif action == "RENICE":
            if value is None or not (-20 <= value <= 19):
                return False, "Nice value must be between -20 and 19."
            proc["nice"] = value
            proc["priority"] = 20 + value
            return True, f"[mock] Changed nice of PID {pid} ({proc['name']}) to {value}."
        else:
            return False, f"Unknown action: {action}"

    # Real Linux execution
    try:
        if action == "SIGTERM":
            os.kill(pid, signal.SIGTERM)
            return True, f"Sent SIGTERM to PID {pid} ({proc['name']})."
        elif action == "SIGKILL":
            os.kill(pid, signal.SIGKILL)
            return True, f"Sent SIGKILL to PID {pid} ({proc['name']})."
        elif action == "SIGSTOP":
            os.kill(pid, signal.SIGSTOP)
            return True, f"Sent SIGSTOP to PID {pid} ({proc['name']})."
        elif action == "SIGCONT":
            os.kill(pid, signal.SIGCONT)
            return True, f"Sent SIGCONT to PID {pid} ({proc['name']})."
        elif action == "RENICE":
            if value is None or not (-20 <= value <= 19):
                return False, "Nice value must be between -20 and 19."
            p = psutil.Process(pid)
            p.nice(value)
            return True, f"Changed nice of PID {pid} ({proc['name']}) to {value}."
        else:
            return False, f"Unknown action: {action}"
    except ProcessLookupError:
        return False, f"Process PID {pid} no longer exists."
    except PermissionError:
        return False, f"Permission denied for {action} on PID {pid}. Try running collector with sudo."
    except Exception as exc:
        return False, f"Error executing {action} on PID {pid}: {exc}"
