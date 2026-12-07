#!/usr/bin/env python3
"""Creates a bounded zombie (Z) process for 20 seconds, then reaps it."""
import os
import sys
import time

if os.name != "posix":
    print("This script requires Linux/POSIX os.fork().")
    sys.exit(1)

pid = os.fork()
if pid == 0:
    # Child exits immediately; becomes a zombie until parent calls wait()
    os._exit(0)
else:
    print(f"Parent PID {os.getpid()} spawned child PID {pid} (now Zombie for 20s)...")
    time.sleep(20)
    os.waitpid(pid, 0)
    print(f"Reaped child PID {pid}.")
