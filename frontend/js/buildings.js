import * as THREE from "three";

// Cache window textures so we don't allocate new canvases for 300+ buildings
const textureCache = new Map();

function hashString(str) {
  let h = 2166136261;
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

function getBuildingArchetype(name) {
  const n = (name || "").toLowerCase();
  if (n === "systemd" || n === "init") return "cityhall";
  if (n.includes("firefox") || n.includes("chrome") || n.includes("chromium")) return "browser";
  if (n.includes("terminal") || n === "bash" || n === "xterm" || n === "zsh") return "terminal";
  if (n.includes("code") || n.includes("gedit") || n.includes("libreoffice")) return "office";
  if (n.includes("python") || n.includes("node") || n.includes("java")) return "factory";
  if (n.includes("mysql") || n.includes("postgres") || n.includes("redis") || n.includes("nginx") || n.includes("apache")) {
    return "datacenter";
  }
  const variant = hashString(n) % 3;
  return `generic_${variant}`;
}

function getWindowTexture(style, litColor) {
  const key = `${style}_${litColor}`;
  if (textureCache.has(key)) return textureCache.get(key);

  const canvas = document.createElement("canvas");
  canvas.width = 128;
  canvas.height = 256;
  const ctx = canvas.getContext("2d");

  // Base facade
  ctx.fillStyle = style === "terminal" ? "#0a110d" : style === "datacenter" ? "#171c24" : "#141a22";
  ctx.fillRect(0, 0, 128, 256);

  const cols = style === "datacenter" ? 4 : 6;
  const rows = style === "datacenter" ? 6 : 14;
  const padX = 128 / cols;
  const padY = 256 / rows;

  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      // Leave some windows dark for realism
      if ((r * 7 + c * 13) % 5 === 0) continue;
      ctx.fillStyle = litColor;
      if (style === "office") {
        ctx.fillRect(c * padX + 2, r * padY + 4, padX - 4, padY - 9);
      } else if (style === "terminal") {
        ctx.fillRect(c * padX + 3, r * padY + 5, padX - 6, 4);
      } else {
        ctx.fillRect(c * padX + 4, r * padY + 4, padX - 8, padY - 8);
      }
    }
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  textureCache.set(key, tex);
  return tex;
}

function createLabelSprite(text) {
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 48;
  const ctx = canvas.getContext("2d");
  ctx.font = "bold 22px Segoe UI, sans-serif";
  ctx.textAlign = "center";
  ctx.fillStyle = "rgba(10, 14, 20, 0.72)";
  ctx.fillRect(28, 6, 200, 34);
  ctx.fillStyle = "#e2e8f0";
  ctx.fillText(text.slice(0, 18), 128, 30);

  const tex = new THREE.CanvasTexture(canvas);
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(7.5, 1.4, 1);
  return sprite;
}

export function cpuToHeatColor(cpu) {
  // Cool blue -> cyan -> amber -> hot orange/red
  if (cpu < 10) return "#38bdf8";
  if (cpu < 35) return "#22d3ee";
  if (cpu < 65) return "#f59e0b";
  return "#ef4444";
}

export function computeDimensions(proc) {
  // Height from RSS memory on a log-ish scale
  const rss = Math.max(1, proc.rss_mb || 1);
  const height = Math.max(2.2, Math.min(36, 2.0 + Math.log2(rss + 1) * 2.8));
  // Footprint width from thread count
  const threads = Math.max(1, proc.threads || 1);
  const width = Math.max(2.6, Math.min(7.5, 2.4 + Math.log2(threads + 1) * 0.85));
  return { height, width };
}

export function createBuilding(proc) {
  const group = new THREE.Group();
  const archetype = getBuildingArchetype(proc.name);
  const { height, width } = computeDimensions(proc);
  const heatColor = cpuToHeatColor(proc.cpu_percent || 0);

  const tex = getWindowTexture(archetype, heatColor);
  const bodyMat = new THREE.MeshStandardMaterial({
    map: tex,
    roughness: archetype === "browser" ? 0.25 : 0.65,
    metalness: archetype === "browser" ? 0.55 : 0.2,
    emissive: new THREE.Color(heatColor),
    emissiveMap: tex,
    emissiveIntensity: 0.45,
  });

  // Main tower
  const bodyGeo = new THREE.BoxGeometry(width, height, width);
  const bodyMesh = new THREE.Mesh(bodyGeo, bodyMat);
  bodyMesh.position.y = height / 2;
  bodyMesh.castShadow = true;
  bodyMesh.receiveShadow = true;
  bodyMesh.userData.pid = proc.pid;
  group.add(bodyMesh);

  // Archetype-specific roof details
  const detailMat = new THREE.MeshStandardMaterial({ color: 0x334155, roughness: 0.5, metalness: 0.4 });

  if (archetype === "cityhall") {
    const tier = new THREE.Mesh(new THREE.BoxGeometry(width * 0.7, 3.5, width * 0.7), detailMat);
    tier.position.y = height + 1.75;
    group.add(tier);
    const spire = new THREE.Mesh(
      new THREE.CylinderGeometry(0.1, 0.35, 6, 8),
      new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x38bdf8, emissiveIntensity: 0.8 })
    );
    spire.position.y = height + 6.5;
    group.add(spire);
  } else if (archetype === "browser") {
    const globe = new THREE.Mesh(
      new THREE.SphereGeometry(width * 0.24, 12, 12),
      new THREE.MeshStandardMaterial({ color: 0x38bdf8, emissive: 0x0284c7, emissiveIntensity: 0.7, wireframe: true })
    );
    globe.position.y = height + width * 0.28;
    group.add(globe);
  } else if (archetype === "factory") {
    for (const dx of [-width * 0.24, width * 0.24]) {
      const chimney = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.36, 3.0, 8), detailMat);
      chimney.position.set(dx, height + 1.5, 0);
      group.add(chimney);
    }
  } else if (archetype === "datacenter") {
    const ac = new THREE.Mesh(new THREE.BoxGeometry(width * 0.6, 0.9, width * 0.45), detailMat);
    ac.position.y = height + 0.45;
    group.add(ac);
  } else if (archetype === "generic_0") {
    const antenna = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.08, 2.5, 6), detailMat);
    antenna.position.y = height + 1.25;
    group.add(antenna);
  }

  // Anomaly beacon (hidden by default)
  const beaconMat = new THREE.MeshBasicMaterial({ color: 0xef4444 });
  const beacon = new THREE.Mesh(new THREE.SphereGeometry(0.55, 10, 10), beaconMat);
  beacon.position.y = height + 2.2;
  beacon.visible = false;
  group.add(beacon);

  // Warning ring on ground (hidden by default)
  const ringGeo = new THREE.RingGeometry(width * 0.75, width * 0.95, 24);
  const ringMat = new THREE.MeshBasicMaterial({ color: 0xef4444, side: THREE.DoubleSide, transparent: true, opacity: 0.8 });
  const ring = new THREE.Mesh(ringGeo, ringMat);
  ring.rotation.x = -Math.PI / 2;
  ring.position.y = 0.08;
  ring.visible = false;
  group.add(ring);

  // Floating label
  const label = createLabelSprite(proc.name);
  label.position.y = height + 3.2;
  group.add(label);

  // Start growth animation from ground
  group.scale.y = 0.05;

  group.userData = {
    pid: proc.pid,
    archetype,
    bodyMesh,
    bodyMat,
    beacon,
    ring,
    label,
    targetScaleY: 1,
    dying: false,
    isAnomalous: false,
  };

  return group;
}

export function updateBuilding(group, proc, isAnomalous) {
  const ud = group.userData;
  const { height } = computeDimensions(proc);
  const baseH = ud.bodyMesh.geometry.parameters.height;
  ud.targetScaleY = height / baseH;

  // State visuals: Zombie (Z) vs Stopped (T) vs Normal
  if (proc.state === "Z") {
    ud.bodyMat.color.setHex(0x4b5563);
    ud.bodyMat.emissiveIntensity = 0.02;
  } else if (proc.state === "T") {
    ud.bodyMat.color.setHex(0x334155);
    ud.bodyMat.emissiveIntensity = 0.0;
  } else {
    ud.bodyMat.color.setHex(0xffffff);
    const heat = cpuToHeatColor(proc.cpu_percent || 0);
    ud.bodyMat.emissive.set(heat);
    ud.bodyMat.emissiveIntensity = 0.25 + Math.min(1.2, (proc.cpu_percent || 0) / 60);
  }

  ud.isAnomalous = isAnomalous;
  ud.beacon.visible = isAnomalous;
  ud.ring.visible = isAnomalous;
}
