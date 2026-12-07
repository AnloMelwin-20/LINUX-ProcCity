"""
FastAPI + WebSocket server for ProcCity.
Samples process telemetry every 1s, runs anomaly detection, logs to SQLite,
and streams snapshots to the Three.js frontend.
"""

import argparse
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Dict, Any, List, Optional, Set

import uvicorn
import yaml
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from collector.actions import execute_action
from collector.anomaly import AnomalyDetector
from collector.db import HistoryDB
from collector.mock_data import MockDataGenerator
from collector.proc_reader import ProcReader
from collector.system_stats import SystemStatsReader


class ActionRequest(BaseModel):
    pid: int
    action: str
    value: Optional[int] = None


class CollectorState:
    def __init__(self, config_path: str, mock_mode: bool):
        with open(config_path, "r", encoding="utf-8") as f:
            self.config = yaml.safe_load(f)

        self.mock_mode = mock_mode
        srv_cfg = self.config.get("server", {})
        self.interval = float(srv_cfg.get("sample_interval_sec", 1.0))
        self.db = HistoryDB(srv_cfg.get("db_path", "proccity.db"))
        self.detector = AnomalyDetector(self.config.get("anomaly", {}))

        if mock_mode:
            self.mock_gen = MockDataGenerator()
            self.proc_reader = None
            self.sys_reader = None
        else:
            self.mock_gen = None
            self.proc_reader = ProcReader()
            self.sys_reader = SystemStatsReader()

        self.clients: Set[WebSocket] = set()
        self.latest_processes: Dict[int, Dict[str, Any]] = {}
        self.latest_payload: Optional[Dict[str, Any]] = None
        self._prev_pids: Set[int] = set()
        self._prev_names: Dict[int, str] = {}

    def sample_once(self) -> Dict[str, Any]:
        if self.mock_mode:
            data = self.mock_gen.sample()
            processes = data["processes"]
            sys_stats = data["system"]
        else:
            processes = self.proc_reader.sample_all()
            sys_stats = self.sys_reader.sample(len(processes))

        current_pids = set(processes.keys())
        created_pids = list(current_pids - self._prev_pids) if self._prev_pids else []
        terminated_pids = list(self._prev_pids - current_pids) if self._prev_pids else []

        events: List[Dict[str, Any]] = []
        for pid in created_pids:
            events.append({"type": "created", "pid": pid, "name": processes[pid]["name"]})
        for pid in terminated_pids:
            events.append({"type": "terminated", "pid": pid, "name": self._prev_names.get(pid, "unknown")})

        anomalies = self.detector.evaluate(processes, created_pids)

        self.db.log_events(events)
        self.db.log_anomalies(anomalies)

        self._prev_pids = current_pids
        self._prev_names = {pid: p["name"] for pid, p in processes.items()}
        self.latest_processes = processes

        payload = {
            "type": "snapshot",
            "ts": time.time(),
            "mock": self.mock_mode,
            "system": sys_stats,
            "processes": list(processes.values()),
            "anomalies": anomalies,
            "events": events,
        }
        self.latest_payload = payload
        return payload


state: Optional[CollectorState] = None


async def sampler_loop():
    while True:
        if state is not None:
            payload = state.sample_once()
            if state.clients:
                msg = json.dumps(payload)
                dead: List[WebSocket] = []
                for ws in list(state.clients):
                    try:
                        await ws.send_text(msg)
                    except Exception:
                        dead.append(ws)
                for ws in dead:
                    state.clients.discard(ws)
        await asyncio.sleep(state.interval if state else 1.0)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(sampler_loop())
    yield
    task.cancel()
    if state:
        state.db.close()


app = FastAPI(title="ProcCity", lifespan=lifespan)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    if state:
        state.clients.add(ws)
        if state.latest_payload:
            await ws.send_text(json.dumps(state.latest_payload))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        if state:
            state.clients.discard(ws)


@app.post("/api/action")
async def post_action(req: ActionRequest):
    if not state:
        return JSONResponse({"success": False, "message": "Collector not initialized"}, status_code=500)

    target_procs = state.mock_gen._procs if state.mock_mode else state.latest_processes
    ok, msg = execute_action(req.pid, req.action, req.value, target_procs, mock_mode=state.mock_mode)
    state.db.log_action(req.pid, req.action, str(req.value) if req.value is not None else None, ok, msg)
    return {"success": ok, "message": msg}


@app.get("/api/history")
async def get_history(limit: int = 100):
    if not state:
        return {"anomalies": [], "events": [], "actions": []}
    return state.db.get_history(limit=limit)


@app.get("/")
async def index():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


def main():
    parser = argparse.ArgumentParser(description="ProcCity Linux Process Telemetry Server")
    parser.add_argument("--mock", action="store_true", help="Run with synthetic mock process data (for Windows/dev)")
    parser.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    parser.add_argument("--port", type=int, default=None, help="Override server port")
    args = parser.parse_args()

    global state
    state = CollectorState(args.config, mock_mode=args.mock)
    srv_cfg = state.config.get("server", {})
    host = srv_cfg.get("host", "0.0.0.0")
    port = args.port or int(srv_cfg.get("port", 8000))

    print(f"Starting ProcCity on http://localhost:{port} (mock={args.mock})")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
