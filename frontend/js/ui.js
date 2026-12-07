import { ProcCityAPI } from "./api.js";
import { CityScene } from "./scene.js";

const procMap = new Map();       // pid -> latest proc object
const procHistory = new Map();   // pid -> { cpu: [], mem: [] }
let latestAnomalies = [];
let selectedPid = null;
let toastTimer = null;

// DOM elements
const connBadge = document.getElementById("conn-badge");
const hudCpu = document.getElementById("hud-cpu");
const hudMem = document.getElementById("hud-mem");
const hudLoad = document.getElementById("hud-load");
const hudProcs = document.getElementById("hud-procs");
const hudAnomalies = document.getElementById("hud-anomalies");

const searchInput = document.getElementById("search-input");
const filterUser = document.getElementById("filter-user");
const filterState = document.getElementById("filter-state");
const filterAnomaly = document.getElementById("filter-anomaly");

const tooltip = document.getElementById("tooltip");
const alertsDrawer = document.getElementById("alerts-drawer");
const alertsList = document.getElementById("alerts-list");
const procPanel = document.getElementById("proc-panel");
const historyModal = document.getElementById("history-modal");
const historyBody = document.getElementById("history-body");

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
}

function drawSparkline(canvasId, values, color) {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  if (!values || values.length < 2) return;
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const range = Math.max(1, max - min);

  ctx.strokeStyle = color;
  ctx.lineWidth = 1.8;
  ctx.beginPath();
  values.forEach((v, i) => {
    const x = (i / (values.length - 1)) * w;
    const y = h - ((v - min) / range) * (h - 6) - 3;
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
}

function updateProcessPanel() {
  if (selectedPid === null) return;
  const p = procMap.get(selectedPid);
  if (!p) {
    procPanel.classList.add("hidden");
    selectedPid = null;
    return;
  }

  document.getElementById("panel-name").textContent = p.name;
  document.getElementById("panel-pid").textContent = `PID ${p.pid}`;
  document.getElementById("panel-user").textContent = p.user;
  document.getElementById("panel-state").textContent = p.state;
  document.getElementById("panel-ppid").textContent = p.ppid;
  document.getElementById("panel-nice").textContent = `${p.nice} / ${p.priority}`;
  document.getElementById("panel-cpu").textContent = `${p.cpu_percent.toFixed(1)}%`;
  document.getElementById("panel-mem").textContent = `${p.rss_mb.toFixed(1)} / ${p.vms_mb.toFixed(1)} MB`;
  document.getElementById("panel-threads").textContent = p.threads;
  document.getElementById("panel-fds").textContent = p.fds;
  document.getElementById("panel-ctxt").textContent = `${p.voluntary_ctxt} / ${p.nonvoluntary_ctxt}`;
  document.getElementById("panel-io").textContent = `${(p.read_bytes / 1024).toFixed(0)}K / ${(p.write_bytes / 1024).toFixed(0)}K`;
  document.getElementById("panel-cmdline").textContent = p.cmdline;

  const hist = procHistory.get(p.pid);
  if (hist) {
    drawSparkline("chart-cpu", hist.cpu, "#38bdf8");
    drawSparkline("chart-mem", hist.mem, "#22c55e");
  }
}

function getVisiblePids(processes, anomalousPids) {
  const q = searchInput.value.trim().toLowerCase();
  const u = filterUser.value;
  const st = filterState.value;
  const anomOnly = filterAnomaly.checked;

  const visible = new Set();
  for (const p of processes) {
    if (q && !p.name.toLowerCase().includes(q) && !String(p.pid).includes(q)) continue;
    if (u && p.user !== u) continue;
    if (st && p.state !== st) continue;
    if (anomOnly && !anomalousPids.has(p.pid)) continue;
    visible.add(p.pid);
  }
  return visible;
}

function renderAlerts(anomalies) {
  if (!anomalies.length) {
    alertsList.innerHTML = '<p class="muted">No active anomalies detected.</p>';
    return;
  }
  alertsList.innerHTML = "";
  for (const a of anomalies) {
    const div = document.createElement("div");
    div.className = `alert-item ${a.severity}`;
    div.innerHTML = `
      <div class="alert-title">
        <span>${a.name} (PID ${a.pid})</span>
        <span>${a.severity.toUpperCase()}</span>
      </div>
      <div class="alert-reason">${a.reason}</div>
    `;
    div.addEventListener("click", () => {
      selectedPid = a.pid;
      procPanel.classList.remove("hidden");
      updateProcessPanel();
      scene.flyToPid(a.pid);
    });
    alertsList.appendChild(div);
  }
}

function updateUserDropdown(processes) {
  const current = filterUser.value;
  const users = Array.from(new Set(processes.map((p) => p.user))).sort();
  if (filterUser.options.length - 1 === users.length) return;
  filterUser.innerHTML = '<option value="">All Users</option>';
  for (const u of users) {
    const opt = document.createElement("option");
    opt.value = u;
    opt.textContent = u;
    filterUser.appendChild(opt);
  }
  filterUser.value = current;
}

// Initialize Three.js scene
const scene = new CityScene(
  document.getElementById("canvas-container"),
  (pid, x, y) => {
    if (pid === null) {
      tooltip.classList.add("hidden");
      return;
    }
    const p = procMap.get(pid);
    if (!p) return;
    tooltip.innerHTML = `<strong>${p.name}</strong> (PID ${p.pid})<br>CPU: ${p.cpu_percent}% | RSS: ${p.rss_mb} MB | State: ${p.state}`;
    tooltip.style.left = `${x + 14}px`;
    tooltip.style.top = `${y + 14}px`;
    tooltip.classList.remove("hidden");
  },
  (pid) => {
    selectedPid = pid;
    procPanel.classList.remove("hidden");
    updateProcessPanel();
  }
);

// Initialize WebSocket API
const api = new ProcCityAPI(
  (snapshot) => {
    const sys = snapshot.system;
    hudCpu.textContent = `${sys.cpu_percent.toFixed(1)}%`;
    hudMem.textContent = `${sys.mem_used_mb.toFixed(0)} / ${sys.mem_total_mb.toFixed(0)} MB`;
    hudLoad.textContent = sys.load_avg.map((v) => v.toFixed(2)).join(" ");
    hudProcs.textContent = sys.process_count;

    latestAnomalies = snapshot.anomalies || [];
    hudAnomalies.textContent = latestAnomalies.length;

    const anomalousPids = new Set(latestAnomalies.map((a) => a.pid));
    procMap.clear();
    for (const p of snapshot.processes) {
      procMap.set(p.pid, p);
      let h = procHistory.get(p.pid);
      if (!h) {
        h = { cpu: [], mem: [] };
        procHistory.set(p.pid, h);
      }
      h.cpu.push(p.cpu_percent);
      h.mem.push(p.rss_mb);
      if (h.cpu.length > 30) h.cpu.shift();
      if (h.mem.length > 30) h.mem.shift();
    }

    updateUserDropdown(snapshot.processes);
    const visiblePids = getVisiblePids(snapshot.processes, anomalousPids);
    scene.syncProcesses(snapshot.processes, anomalousPids, visiblePids);
    renderAlerts(latestAnomalies);
    updateProcessPanel();
  },
  (status) => {
    if (status === "connected") {
      connBadge.textContent = "Live";
      connBadge.className = "badge badge-ok";
    } else if (status === "connecting") {
      connBadge.textContent = "Connecting";
      connBadge.className = "badge badge-warn";
    } else {
      connBadge.textContent = "Offline";
      connBadge.className = "badge badge-err";
    }
  }
);

api.connect();

// UI event listeners
document.getElementById("btn-topview").addEventListener("click", () => scene.toggleTopView());
document.getElementById("btn-daynight").addEventListener("click", () => scene.toggleDayNight());
document.getElementById("btn-toggle-alerts").addEventListener("click", () => alertsDrawer.classList.toggle("hidden"));
document.getElementById("btn-close-alerts").addEventListener("click", () => alertsDrawer.classList.add("hidden"));
document.getElementById("btn-close-panel").addEventListener("click", () => {
  procPanel.classList.add("hidden");
  selectedPid = null;
});

// Control action buttons
document.querySelectorAll(".action-buttons button").forEach((btn) => {
  btn.addEventListener("click", async () => {
    if (selectedPid === null) return;
    const action = btn.dataset.action;
    if (!confirm(`Send ${action} to PID ${selectedPid}?`)) return;
    const res = await api.sendAction(selectedPid, action);
    showToast(res.message);
  });
});

document.getElementById("btn-renice").addEventListener("click", async () => {
  if (selectedPid === null) return;
  const val = parseInt(document.getElementById("renice-val").value, 10);
  if (!confirm(`Change nice value of PID ${selectedPid} to ${val}?`)) return;
  const res = await api.sendAction(selectedPid, "RENICE", val);
  showToast(res.message);
});

// History modal
let cachedHistory = null;
let currentTab = "anomalies";

function renderHistoryTab() {
  if (!cachedHistory) return;
  const rows = cachedHistory[currentTab] || [];
  if (!rows.length) {
    historyBody.innerHTML = '<p class="muted">No records yet.</p>';
    return;
  }
  historyBody.innerHTML = rows
    .map((r) => {
      const timeStr = new Date(r.ts * 1000).toLocaleTimeString();
      if (currentTab === "anomalies") {
        return `<div class="history-row">[${timeStr}] <strong>${r.name} (${r.pid})</strong> [${r.severity}] - ${r.reason}</div>`;
      }
      if (currentTab === "events") {
        return `<div class="history-row">[${timeStr}] ${r.event_type.toUpperCase()} - ${r.name} (PID ${r.pid})</div>`;
      }
      return `<div class="history-row">[${timeStr}] ${r.action} PID ${r.pid} -> ${r.message}</div>`;
    })
    .join("");
}

document.getElementById("btn-history").addEventListener("click", async () => {
  historyModal.classList.remove("hidden");
  cachedHistory = await api.fetchHistory(100);
  renderHistoryTab();
});

document.getElementById("btn-close-history").addEventListener("click", () => {
  historyModal.classList.add("hidden");
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentTab = btn.dataset.tab;
    renderHistoryTab();
  });
});
