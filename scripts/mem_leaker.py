#!/usr/bin/env python3
"""Bounded memory leaker: grows RSS by ~4 MB/s for 30 seconds, then exits."""
import os
import time

print(f"Memory leaker started (PID {os.getpid()}). Growing for 30s...")
chunks = []
for i in range(30):
    chunks.append(bytearray(4 * 1024 * 1024))  # 4 MB
    chunks[-1][0] = 1  # Touch page so Linux maps it into RSS
    time.sleep(1.0)
print("Holding memory for 5s...")
time.sleep(5)
chunks.clear()
print("Memory leaker finished.")
