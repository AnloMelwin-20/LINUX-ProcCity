#!/usr/bin/env python3
"""Bounded thread bomber: spawns 80 sleeping threads for 20 seconds."""
import os
import threading
import time

stop_event = threading.Event()

def worker():
    stop_event.wait(20)

print(f"Thread bomber started (PID {os.getpid()}). Spawning 80 threads...")
threads = []
for _ in range(80):
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    threads.append(t)

time.sleep(20)
stop_event.set()
for t in threads:
    t.join()
print("Thread bomber finished.")
