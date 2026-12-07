"""
SQLite persistence for anomalies, process lifecycle events, and control actions.
"""

import sqlite3
import time
from typing import List, Dict, Any, Optional


class HistoryDB:
    def __init__(self, db_path: str = "proccity.db"):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_tables()

    def _init_tables(self):
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS anomalies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                pid INTEGER NOT NULL,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                severity TEXT NOT NULL,
                score REAL NOT NULL,
                reason TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                event_type TEXT NOT NULL,
                pid INTEGER NOT NULL,
                name TEXT NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts REAL NOT NULL,
                pid INTEGER NOT NULL,
                action TEXT NOT NULL,
                value TEXT,
                success INTEGER NOT NULL,
                message TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    def log_anomalies(self, anomalies: List[Dict[str, Any]]):
        if not anomalies:
            return
        now = time.time()
        self.conn.executemany(
            "INSERT INTO anomalies (ts, pid, name, type, severity, score, reason) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(now, a["pid"], a["name"], a["type"], a["severity"], a["score"], a["reason"]) for a in anomalies],
        )
        self.conn.commit()

    def log_events(self, events: List[Dict[str, Any]]):
        if not events:
            return
        now = time.time()
        self.conn.executemany(
            "INSERT INTO events (ts, event_type, pid, name) VALUES (?, ?, ?, ?)",
            [(now, e["type"], e["pid"], e["name"]) for e in events],
        )
        self.conn.commit()

    def log_action(self, pid: int, action: str, value: Optional[str], success: bool, message: str):
        self.conn.execute(
            "INSERT INTO actions (ts, pid, action, value, success, message) VALUES (?, ?, ?, ?, ?, ?)",
            (time.time(), pid, action, value, 1 if success else 0, message),
        )
        self.conn.commit()

    def get_history(self, limit: int = 100) -> Dict[str, List[Dict[str, Any]]]:
        cur = self.conn.cursor()
        anomalies = [
            dict(row)
            for row in cur.execute("SELECT * FROM anomalies ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        ]
        events = [
            dict(row)
            for row in cur.execute("SELECT * FROM events ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        ]
        actions = [
            dict(row)
            for row in cur.execute("SELECT * FROM actions ORDER BY ts DESC LIMIT ?", (limit,)).fetchall()
        ]
        return {"anomalies": anomalies, "events": events, "actions": actions}

    def close(self):
        self.conn.close()
