#!/usr/bin/env python3
"""Bounded CPU burner: saturates 1 CPU core for 20 seconds."""
import os
import time

print(f"CPU burner started (PID {os.getpid()}). Running for 20s...")
end = time.time() + 20
x = 0
while time.time() < end:
    x = (x + 1) % 1000003
print("CPU burner finished.")
