// District classification and non-overlapping grid layout with streets.

const CELL_SIZE = 10;
const BLOCK_GAP = 4; // extra street width every 3 buildings

export function classifyDistrict(proc) {
  const name = (proc.name || "").toLowerCase();
  if (proc.pid === 1 || name === "systemd" || name === "init") {
    return "center";
  }
  if (
    name.includes("firefox") ||
    name.includes("chrome") ||
    name.includes("chromium") ||
    name.includes("gnome") ||
    name.includes("code") ||
    name.includes("vscode") ||
    name.includes("gedit") ||
    name.includes("libreoffice") ||
    name.includes("xterm") ||
    name === "bash" ||
    name === "zsh"
  ) {
    return "desktop";
  }
  if (
    name.includes("nginx") ||
    name.includes("apache") ||
    name.includes("mysql") ||
    name.includes("postgres") ||
    name.includes("redis") ||
    name.includes("docker") ||
    name === "cron" ||
    name === "cupsd" ||
    name === "rsyslogd" ||
    name === "snapd"
  ) {
    return "daemons";
  }
  if (
    proc.user === "root" ||
    proc.ppid === 2 ||
    proc.pid === 2 ||
    name.startsWith("k") ||
    name.includes("systemd-") ||
    name.includes("dbus") ||
    name.includes("network")
  ) {
    return "system";
  }
  return "user";
}

export class CityLayout {
  constructor() {
    // pid -> { x, z, district }
    this.slots = new Map();
    this.occupied = new Set();
  }

  _slotKey(x, z) {
    return `${x},${z}`;
  }

  _quadrantSigns(district) {
    switch (district) {
      case "system":  return [-1, -1]; // NW
      case "desktop": return [1, -1];  // NE
      case "daemons": return [-1, 1];  // SW
      case "user":    return [1, 1];   // SE
      default:        return [0, 0];
    }
  }

  getPosition(proc) {
    if (this.slots.has(proc.pid)) {
      return this.slots.get(proc.pid);
    }

    const district = classifyDistrict(proc);
    if (district === "center") {
      const pos = { x: 0, z: 0, district };
      this.slots.set(proc.pid, pos);
      this.occupied.add(this._slotKey(0, 0));
      return pos;
    }

    const [sx, sz] = this._quadrantSigns(district);
    // Spiral/grid outward from the avenue intersection (offset by 18 units for main boulevards)
    const baseOffset = 18;
    for (let ring = 0; ring < 30; ring++) {
      for (let gx = 0; gx <= ring; gx++) {
        for (let gz = 0; gz <= ring; gz++) {
          if (gx !== ring && gz !== ring) continue;
          const x = sx * (baseOffset + gx * CELL_SIZE + Math.floor(gx / 3) * BLOCK_GAP);
          const z = sz * (baseOffset + gz * CELL_SIZE + Math.floor(gz / 3) * BLOCK_GAP);
          const key = this._slotKey(x, z);
          if (!this.occupied.has(key)) {
            this.occupied.add(key);
            const pos = { x, z, district };
            this.slots.set(proc.pid, pos);
            return pos;
          }
        }
      }
    }

    const fallback = { x: sx * 120, z: sz * 120, district };
    this.slots.set(proc.pid, fallback);
    return fallback;
  }

  release(pid) {
    const pos = this.slots.get(pid);
    if (pos) {
      this.occupied.delete(this._slotKey(pos.x, pos.z));
      this.slots.delete(pid);
    }
  }
}
