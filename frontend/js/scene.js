import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { CityLayout } from "./city_layout.js";
import { createBuilding, updateBuilding } from "./buildings.js";

export class CityScene {
  constructor(container, onHover, onSelect) {
    this.container = container;
    this.onHover = onHover;
    this.onSelect = onSelect;
    this.layout = new CityLayout();
    this.buildings = new Map(); // pid -> THREE.Group
    this.dyingBuildings = [];
    this.cars = [];
    this.parentLines = null;
    this.isNight = true;
    this.isTopView = false;
    this.flyTarget = null;
    this.flyCamPos = null;

    this._initScene();
    this._initEnvironment();
    this._initTraffic();
    this._initInteraction();
    this._animate();
  }

  _initScene() {
    const w = window.innerWidth;
    const h = window.innerHeight;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x090d14);
    this.scene.fog = new THREE.FogExp2(0x090d14, 0.0042);

    this.camera = new THREE.PerspectiveCamera(50, w / h, 0.5, 600);
    this.camera.position.set(70, 58, 70);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.06;
    this.controls.maxPolarAngle = Math.PI / 2 - 0.04;
    this.controls.minDistance = 12;
    this.controls.maxDistance = 260;

    // Post-processing bloom for glowing windows
    this.composer = new EffectComposer(this.renderer);
    this.composer.addPass(new RenderPass(this.scene, this.camera));
    this.bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.55, 0.4, 0.72);
    this.composer.addPass(this.bloomPass);
    this.composer.addPass(new OutputPass());

    window.addEventListener("resize", () => {
      const nw = window.innerWidth;
      const nh = window.innerHeight;
      this.camera.aspect = nw / nh;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(nw, nh);
      this.composer.setSize(nw, nh);
    });
  }

  _initEnvironment() {
    this.hemiLight = new THREE.HemisphereLight(0x94a3b8, 0x0f172a, 0.65);
    this.scene.add(this.hemiLight);

    this.dirLight = new THREE.DirectionalLight(0xe2e8f0, 1.1);
    this.dirLight.position.set(60, 100, 45);
    this.dirLight.castShadow = true;
    this.dirLight.shadow.mapSize.set(2048, 2048);
    this.dirLight.shadow.camera.near = 10;
    this.dirLight.shadow.camera.far = 260;
    const d = 120;
    this.dirLight.shadow.camera.left = -d;
    this.dirLight.shadow.camera.right = d;
    this.dirLight.shadow.camera.top = d;
    this.dirLight.shadow.camera.bottom = -d;
    this.scene.add(this.dirLight);

    // Ground
    const groundGeo = new THREE.PlaneGeometry(500, 500);
    const groundMat = new THREE.MeshStandardMaterial({ color: 0x0f141c, roughness: 0.92 });
    const ground = new THREE.Mesh(groundGeo, groundMat);
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    this.scene.add(ground);

    // Main boulevards
    const roadMat = new THREE.MeshStandardMaterial({ color: 0x1b222c, roughness: 0.85 });
    const roadNS = new THREE.Mesh(new THREE.PlaneGeometry(14, 420), roadMat);
    roadNS.rotation.x = -Math.PI / 2;
    roadNS.position.y = 0.02;
    this.scene.add(roadNS);

    const roadEW = new THREE.Mesh(new THREE.PlaneGeometry(420, 14), roadMat);
    roadEW.rotation.x = -Math.PI / 2;
    roadEW.position.y = 0.025;
    this.scene.add(roadEW);

    // Lane markings
    const markMat = new THREE.MeshBasicMaterial({ color: 0x475569 });
    for (let i = -180; i <= 180; i += 10) {
      if (Math.abs(i) < 10) continue;
      const m1 = new THREE.Mesh(new THREE.PlaneGeometry(0.3, 4), markMat);
      m1.rotation.x = -Math.PI / 2;
      m1.position.set(0, 0.03, i);
      this.scene.add(m1);

      const m2 = new THREE.Mesh(new THREE.PlaneGeometry(4, 0.3), markMat);
      m2.rotation.x = -Math.PI / 2;
      m2.position.set(i, 0.03, 0);
      this.scene.add(m2);
    }
  }

  _initTraffic() {
    const carGeo = new THREE.BoxGeometry(0.9, 0.45, 1.8);
    for (let i = 0; i < 24; i++) {
      const isNS = i % 2 === 0;
      const dir = i % 4 < 2 ? 1 : -1;
      const color = dir > 0 ? 0x38bdf8 : 0xf59e0b;
      const mat = new THREE.MeshBasicMaterial({ color });
      const car = new THREE.Mesh(carGeo, mat);
      const lane = dir * 3.2;
      const pos = (Math.random() - 0.5) * 320;
      if (isNS) {
        car.position.set(lane, 0.25, pos);
      } else {
        car.rotation.y = Math.PI / 2;
        car.position.set(pos, 0.25, lane);
      }
      car.userData = { isNS, dir, speed: 0.28 + Math.random() * 0.22 };
      this.scene.add(car);
      this.cars.push(car);
    }
  }

  _initInteraction() {
    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();
    this._pointerDownPos = { x: 0, y: 0 };

    const dom = this.renderer.domElement;
    dom.addEventListener("pointermove", (e) => {
      this.mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
      this.mouse.y = -(e.clientY / window.innerHeight) * 2 + 1;
      this.raycaster.setFromCamera(this.mouse, this.camera);
      const meshes = Array.from(this.buildings.values()).map((g) => g.userData.bodyMesh);
      const hits = this.raycaster.intersectObjects(meshes, false);
      if (hits.length > 0) {
        const pid = hits[0].object.userData.pid;
        this.onHover(pid, e.clientX, e.clientY);
      } else {
        this.onHover(null, e.clientX, e.clientY);
      }
    });

    dom.addEventListener("pointerdown", (e) => {
      this._pointerDownPos = { x: e.clientX, y: e.clientY };
    });

    dom.addEventListener("pointerup", (e) => {
      const dist = Math.hypot(e.clientX - this._pointerDownPos.x, e.clientY - this._pointerDownPos.y);
      if (dist > 5) return; // Ignore orbit drags
      this.mouse.x = (e.clientX / window.innerWidth) * 2 - 1;
      this.mouse.y = -(e.clientY / window.innerHeight) * 2 + 1;
      this.raycaster.setFromCamera(this.mouse, this.camera);
      const meshes = Array.from(this.buildings.values()).map((g) => g.userData.bodyMesh);
      const hits = this.raycaster.intersectObjects(meshes, false);
      if (hits.length > 0) {
        const pid = hits[0].object.userData.pid;
        this.onSelect(pid);
        this.flyToPid(pid);
      }
    });
  }

  toggleDayNight() {
    this.isNight = !this.isNight;
    if (this.isNight) {
      this.scene.background.setHex(0x090d14);
      this.scene.fog.color.setHex(0x090d14);
      this.hemiLight.intensity = 0.65;
      this.dirLight.intensity = 1.1;
      this.bloomPass.strength = 0.55;
    } else {
      this.scene.background.setHex(0x94a3b8);
      this.scene.fog.color.setHex(0x94a3b8);
      this.hemiLight.intensity = 1.25;
      this.dirLight.intensity = 1.6;
      this.bloomPass.strength = 0.18;
    }
  }

  toggleTopView() {
    this.isTopView = !this.isTopView;
    if (this.isTopView) {
      this.flyTarget = new THREE.Vector3(0, 0, 0);
      this.flyCamPos = new THREE.Vector3(0, 175, 0.1);
    } else {
      this.flyTarget = new THREE.Vector3(0, 0, 0);
      this.flyCamPos = new THREE.Vector3(70, 58, 70);
    }
  }

  flyToPid(pid) {
    const b = this.buildings.get(pid);
    if (!b) return;
    this.flyTarget = new THREE.Vector3(b.position.x, 4, b.position.z);
    this.flyCamPos = new THREE.Vector3(b.position.x + 22, 20, b.position.z + 22);
  }

  syncProcesses(processes, anomalousPids, visiblePids) {
    const activeSet = new Set(processes.map((p) => p.pid));

    // Remove terminated buildings with collapse animation
    for (const [pid, group] of this.buildings.entries()) {
      if (!activeSet.has(pid)) {
        group.userData.dying = true;
        this.dyingBuildings.push(group);
        this.buildings.delete(pid);
        this.layout.release(pid);
      }
    }

    // Create or update active buildings
    for (const proc of processes) {
      let group = this.buildings.get(proc.pid);
      if (!group) {
        group = createBuilding(proc);
        const pos = this.layout.getPosition(proc);
        group.position.set(pos.x, 0, pos.z);
        this.scene.add(group);
        this.buildings.set(proc.pid, group);
      }
      group.visible = visiblePids.has(proc.pid);
      updateBuilding(group, proc, anomalousPids.has(proc.pid));
    }

    this._updateParentLines(processes, visiblePids);
    this._drawMinimap(processes, anomalousPids);
  }

  _updateParentLines(processes, visiblePids) {
    if (this.parentLines) {
      this.scene.remove(this.parentLines);
      this.parentLines.geometry.dispose();
    }
    const points = [];
    for (const proc of processes) {
      if (!visiblePids.has(proc.pid) || !visiblePids.has(proc.ppid)) continue;
      const child = this.buildings.get(proc.pid);
      const parent = this.buildings.get(proc.ppid);
      if (child && parent && proc.ppid > 1) {
        points.push(parent.position.x, 0.2, parent.position.z);
        points.push(child.position.x, 0.2, child.position.z);
      }
    }
    if (points.length === 0) return;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    const mat = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.22 });
    this.parentLines = new THREE.LineSegments(geo, mat);
    this.scene.add(this.parentLines);
  }

  _drawMinimap(processes, anomalousPids) {
    const canvas = document.getElementById("minimap");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    // Crosshair roads
    ctx.strokeStyle = "rgba(255,255,255,0.15)";
    ctx.beginPath();
    ctx.moveTo(80, 0); ctx.lineTo(80, 160);
    ctx.moveTo(0, 80); ctx.lineTo(160, 80);
    ctx.stroke();

    for (const proc of processes) {
      const b = this.buildings.get(proc.pid);
      if (!b || !b.visible) continue;
      const mx = 80 + b.position.x * 0.55;
      const mz = 80 + b.position.z * 0.55;
      ctx.fillStyle = anomalousPids.has(proc.pid) ? "#ef4444" : "#38bdf8";
      ctx.fillRect(mx - 1.5, mz - 1.5, 3, 3);
    }
  }

  _animate() {
    requestAnimationFrame(() => this._animate());
    const t = performance.now() * 0.003;

    // Smooth camera fly-to
    if (this.flyTarget && this.flyCamPos) {
      this.controls.target.lerp(this.flyTarget, 0.08);
      this.camera.position.lerp(this.flyCamPos, 0.08);
      if (this.camera.position.distanceTo(this.flyCamPos) < 0.6) {
        this.flyTarget = null;
        this.flyCamPos = null;
      }
    }

    // Building growth & anomaly pulse
    for (const group of this.buildings.values()) {
      const ud = group.userData;
      group.scale.y += (ud.targetScaleY - group.scale.y) * 0.12;
      if (ud.isAnomalous) {
        const pulse = 0.6 + 0.4 * Math.sin(t * 2.5);
        ud.beacon.scale.setScalar(0.8 + pulse * 0.6);
        ud.ring.material.opacity = 0.35 + pulse * 0.55;
      }
    }

    // Dying buildings sink into ground
    for (let i = this.dyingBuildings.length - 1; i >= 0; i--) {
      const g = this.dyingBuildings[i];
      g.scale.y *= 0.85;
      g.position.y -= 0.15;
      if (g.scale.y < 0.03) {
        this.scene.remove(g);
        this.dyingBuildings.splice(i, 1);
      }
    }

    // Traffic movement
    for (const car of this.cars) {
      const { isNS, dir, speed } = car.userData;
      if (isNS) {
        car.position.z += dir * speed;
        if (Math.abs(car.position.z) > 170) car.position.z = -dir * 170;
      } else {
        car.position.x += dir * speed;
        if (Math.abs(car.position.x) > 170) car.position.x = -dir * 170;
      }
    }

    this.controls.update();
    this.composer.render();
  }
}
