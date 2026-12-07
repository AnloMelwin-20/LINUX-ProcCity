#!/usr/bin/env python3
"""Bounded file descriptor leaker: opens 300 temp files for 20 seconds, then cleans up."""
import os
import tempfile
import time

print(f"FD leaker started (PID {os.getpid()}). Opening 300 temp files...")
files = []
try:
    for _ in range(300):
        files.append(tempfile.TemporaryFile())
    time.sleep(20)
finally:
    for f in files:
        f.close()
print("FD leaker finished and closed all files.")
