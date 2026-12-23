import * as THREE from 'three';
import { canvasTexture, makeBallTextures, dashTexture, woodTexture } from './textures.js';
window.__booted = true;

/* ================= config ================= */
const TW = 2.24, TH = 1.12;          // área útil da mesa
const R = 0.046;                     // raio da bola
const PC_R = 0.078, PS_R = 0.068;    // raio de captura das caçapas (canto / lateral)
const MOUTH = 0.09;                  // zona sem borda perto das caçapas de canto
const SMOUTH = 0.058;                // meia-largura da boca da caçapa lateral
const CLAMP = 0.022;                 // trava externa (bola não escapa pela boca)
const REST = 0.88, BREST = 0.95;     // restituição (borda / bola-bola)
const STOP_V = 0.02, MAX_V = 4.9;    // velocidade de parada / tacada máxima
const SUB = 5;                       // sub-passos de física por frame
const PIX = 1;                       // render em resolução cheia (nitidez)

const POCKETS = [
  { x: -TW / 2, y: -TH / 2, r: PC_R, corner: true },
  { x:  TW / 2, y: -TH / 2, r: PC_R, corner: true },
  { x: -TW / 2, y:  TH / 2, r: PC_R, corner: true },
  { x:  TW / 2, y:  TH / 2, r: PC_R, corner: true },
  { x: 0, y: -TH / 2 - 0.012, r: PS_R, corner: false },
  { x: 0, y:  TH / 2 + 0.012, r: PS_R, corner: false },
];

const COLORS = {
  1: '#ffd500', 2: '#2b5fe0', 3: '#e02832', 4: '#8a2be2', 5: '#ff7f1e',
  6: '#1fa04a', 7: '#96322c', 8: '#181820',
  9: '#ffd500', 10: '#2b5fe0', 11: '#e02832', 12: '#8a2be2', 13: '#ff7f1e',
  14: '#1fa04a', 15: '#96322c',
};

// modo história: campana estilo Side Pocket (bolas em ordem, chances limitadas, meta de pontos)
const STAGES = [
  { name: 'BAR DA ESQUINA',  balls: 6,  chances: 9,  meta: 800 },
  { name: 'GARAGEM',         balls: 8,  chances: 11, meta: 1200 },
  { name: 'CLUBE VERDE',     balls: 10, chances: 13, meta: 1700 },
  { name: 'SALÃO STAR',      balls: 12, chances: 15, meta: 2300 },
  { name: 'CASSINO DOURADO', balls: 14, chances: 17, meta: 3000 },
  { name: 'MEGA ARENA',      balls: 15, chances: 18, meta: 3800 },
];

/* ================= renderer / cena ================= */
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1);
document.getElementById('game').appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x04050c);

let camera = null, viewW = 3, viewH = 1.7;

function resize() {
  const w = Math.max(2, Math.floor(innerWidth / PIX));
  const h = Math.max(2, Math.floor(innerHeight / PIX));
  renderer.setSize(w, h, false);
  const aspect = w / h;
  viewH = Math.max(TH + 0.62, (TW + 0.95) / aspect);
  viewW = viewH * aspect;
  camera = new THREE.OrthographicCamera(-viewW / 2, viewW / 2, viewH / 2, -viewH / 2, 0.1, 30);
  camera.position.set(0, 0, 8);
  camera.lookAt(0, 0, 0);
}
addEventListener('resize', resize);
resize();

// fonte pixel p/ textos em canvas (se não carregar, usa monospace)
if (document.fonts && document.fonts.load) document.fonts.load('22px "Press Start 2P"');

/* ================= texturas procedurais (mesa / chão) ================= */
// feltro: verde-escuro + ruído + grid neon faint + marcações
const feltTex = canvasTexture(1024, 512, (g, w, h) => {
  g.fillStyle = '#0a2e22'; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 12000; i++) {
    g.fillStyle = Math.random() < 0.5 ? 'rgba(255,255,255,.02)' : 'rgba(0,0,0,.03)';
    g.fillRect((Math.random() * w) | 0, (Math.random() * h) | 0, 1, 1);
  }
  g.strokeStyle = 'rgba(0,240,255,.05)'; g.lineWidth = 1;
  for (let x = 0; x <= w; x += 64) { g.beginPath(); g.moveTo(x + .5, 0); g.lineTo(x + .5, h); g.stroke(); }
  for (let y = 0; y <= h; y += 64) { g.beginPath(); g.moveTo(0, y + .5); g.lineTo(w, y + .5); g.stroke(); }
  const hx = w / 4, fx = (w * 3) / 4; // linha da cabeça / ponto dos pés
  g.strokeStyle = 'rgba(255,255,255,.10)';
  g.beginPath(); g.moveTo(hx, 0); g.lineTo(hx, h); g.stroke();
  g.fillStyle = 'rgba(255,255,255,.25)';
  for (const [sx, sy] of [[fx, h / 2], [hx, h / 2]]) { g.beginPath(); g.arc(sx, sy, 5, 0, 7); g.fill(); }
  const grad = g.createRadialGradient(w / 2, h / 2, h * 0.35, w / 2, h / 2, w * 0.62);
  grad.addColorStop(0, 'rgba(0,0,0,0)'); grad.addColorStop(1, 'rgba(0,0,0,.42)');
  g.fillStyle = grad; g.fillRect(0, 0, w, h);
});

// grade synthwave no "chão" ao redor da mesa
const gridTex = canvasTexture(128, 128, (g, w, h) => {
  g.fillStyle = '#060814'; g.fillRect(0, 0, w, h);
  g.strokeStyle = '#12152e'; g.lineWidth = 1;
  for (let i = 0; i <= w; i += 16) {
    g.beginPath(); g.moveTo(i + .5, 0); g.lineTo(i + .5, h); g.stroke();
    g.beginPath(); g.moveTo(0, i + .5); g.lineTo(w, i + .5); g.stroke();
  }
  g.strokeStyle = '#1d2150';
  for (let i = 0; i <= w; i += 64) {
    g.beginPath(); g.moveTo(i + .5, 0); g.lineTo(i + .5, h); g.stroke();
    g.beginPath(); g.moveTo(0, i + .5); g.lineTo(w, i + .5); g.stroke();
  }
});
gridTex.wrapS = gridTex.wrapT = THREE.RepeatWrapping;
gridTex.repeat.set(7, 4);

// brilho radial (glow)
const glowTex = canvasTexture(64, 64, (g) => {
  const gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  gr.addColorStop(0, 'rgba(255,255,255,1)');
  gr.addColorStop(0.4, 'rgba(255,255,255,.35)');
  gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
});

// pontinho p/ partículas
const dotTex = canvasTexture(32, 32, (g) => {
  const gr = g.createRadialGradient(16, 16, 0, 16, 16, 16);
  gr.addColorStop(0, 'rgba(255,255,255,1)');
  gr.addColorStop(0.5, 'rgba(255,255,255,.6)');
  gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 32, 32);
});

/* ================= construção da mesa ================= */
const table = new THREE.Group();
scene.add(table);

const floor = new THREE.Mesh(new THREE.PlaneGeometry(14, 8), new THREE.MeshBasicMaterial({ map: gridTex }));
floor.position.z = -0.06;
table.add(floor);

const under = new THREE.Sprite(new THREE.SpriteMaterial({
  map: glowTex, color: 0x00f0ff, transparent: true, opacity: 0.10,
  blending: THREE.AdditiveBlending, depthWrite: false,
}));
under.scale.set(3.6, 2.2, 1);
under.position.z = -0.05;
table.add(under);

const frame = new THREE.Mesh(new THREE.PlaneGeometry(TW + 0.40, TH + 0.40), new THREE.MeshBasicMaterial({ color: 0x0c0d1c }));
frame.position.z = -0.004;
table.add(frame);

const felt = new THREE.Mesh(new THREE.PlaneGeometry(TW, TH), new THREE.MeshBasicMaterial({ map: feltTex }));
table.add(felt);

const railMat = new THREE.MeshBasicMaterial({ color: 0x181a36 });
const RAIL_T = 0.17;
function rail(w, h, x, y) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), railMat);
  m.position.set(x, y, -0.002);
  table.add(m);
}
rail(TW + 0.40, RAIL_T, 0, TH / 2 + RAIL_T / 2);
rail(TW + 0.40, RAIL_T, 0, -TH / 2 - RAIL_T / 2);
rail(RAIL_T, TH, -TW / 2 - RAIL_T / 2, 0);
rail(RAIL_T, TH, TW / 2 + RAIL_T / 2, 0);

// borda de neon (fio de luz interna dos cushions)
const neonMat = new THREE.MeshBasicMaterial({ color: 0x00f0ff });
function neon(w, h, x, y) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), neonMat);
  m.position.set(x, y, 0.001);
  table.add(m);
}
neon(TW, 0.012, 0, TH / 2 + 0.006);
neon(TW, 0.012, 0, -TH / 2 - 0.006);
neon(0.012, TH, -TW / 2 - 0.006, 0);
neon(0.012, TH, TW / 2 + 0.006, 0);

//loses (marcas nos trilhos)
const diaMat = new THREE.MeshBasicMaterial({ color: 0x2e5f74 });
const diaGeo = new THREE.PlaneGeometry(0.02, 0.02);
for (const x of [-0.84, -0.28, 0.28, 0.84]) {
  for (const y of [-(TH / 2 + 0.085), TH / 2 + 0.085]) {
    const m = new THREE.Mesh(diaGeo, diaMat); m.position.set(x, y, 0.001); table.add(m);
  }
}
for (const y of [-0.28, 0.28]) {
  for (const x of [-(TW / 2 + 0.085), TW / 2 + 0.085]) {
    const m = new THREE.Mesh(diaGeo, diaMat); m.position.set(x, y, 0.001); table.add(m);
  }
}

// caçapas: buraco + anel neon pulsante + glow
const pocketRings = [];
for (const p of POCKETS) {
  const hole = new THREE.Mesh(new THREE.CircleGeometry(p.r * 0.95, 24), new THREE.MeshBasicMaterial({ color: 0x000000 }));
  hole.position.set(p.x, p.y, 0.0015);
  table.add(hole);
  const col = p.corner ? 0xff2bd6 : 0x00f0ff;
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(p.r * 0.98, p.r * 1.22, 28),
    new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.9 })
  );
  ring.position.set(p.x, p.y, 0.002);
  table.add(ring);
  pocketRings.push(ring);
  const gl = new THREE.Sprite(new THREE.SpriteMaterial({
    map: glowTex, color: col, transparent: true, opacity: 0.22,
    blending: THREE.AdditiveBlending, depthWrite: false,
  }));
  gl.scale.set(p.r * 5, p.r * 5, 1);
  gl.position.set(p.x, p.y, 0.001);
  table.add(gl);
}

/* ================= bolas ================= */
const ballGeo = new THREE.CircleGeometry(R, 26);
const shadowGeo = new THREE.CircleGeometry(R * 1.02, 26);
const shadowMat = new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.32 });

let balls = [];
let cue = null;

function makeBall(n) {
  const tex = makeBallTextures(n);            // { numbered, plain } — plain usado ao rolar
  const mat = new THREE.MeshBasicMaterial({ map: tex.numbered });
  const mesh = new THREE.Mesh(ballGeo, mat);
  const shadow = new THREE.Mesh(shadowGeo, shadowMat);
  scene.add(mesh);
  scene.add(shadow);
  return {
    n, x: 0, y: 0, vx: 0, vy: 0, mesh, shadow,
    texNum: tex.numbered, texPlain: tex.plain,
    potted: false, sinkT: -1, px: 0, py: 0, cx: 0, cy: 0,
    colorHex: n === 0 ? 0x00f0ff : parseInt(COLORS[n].slice(1), 16),
  };
}

// alterna os números das bolas: off enquanto rolam, on ao voltar para a mira
// (bola branca e bolas já afundadas não mudam)
function setBallNumbers(on) {
  for (const b of balls) {
    if (b.potted || b.n === 0) continue;
    b.mesh.material.map = on ? b.texNum : b.texPlain;
    b.mesh.material.needsUpdate = true;
  }
}

// monta o triângulo com `count` bolas numeradas 1..count (embaralhadas)
function rack(count = 15) {
  for (const b of balls) {
    scene.remove(b.mesh); scene.remove(b.shadow);
    b.mesh.material.map.dispose(); b.mesh.material.dispose();
  }
  balls = [];
  cue = makeBall(0);
  cue.x = -TW / 4; cue.y = 0;
  balls.push(cue);

  const pool = [];
  for (let i = 1; i <= count; i++) pool.push(i);
  for (let i = pool.length - 1; i > 0; i--) {
    const j = (Math.random() * (i + 1)) | 0;
    [pool[i], pool[j]] = [pool[j], pool[i]];
  }
  // posições em linha (1..5); última linha parcial fica centralizada
  const slots = [];
  for (let row = 0; row < 5 && slots.length < count; row++) {
    let m = row + 1;
    if (slots.length + m > count) m = count - slots.length;
    const k0 = (row + 1 - m) / 2;
    for (let j = 0; j < m; j++) slots.push({ row, k: k0 + j });
  }
  const dx = 2 * R * 0.87 + 0.002, dy = 2 * R + 0.003;
  for (let i = 0; i < slots.length; i++) {
    const b = makeBall(pool[i]);
    b.x = TW / 4 + slots[i].row * dx;
    b.y = (slots[i].k - slots[i].row / 2) * dy;
    balls.push(b);
  }
  syncMeshes();
}

function syncMeshes() {
  for (const b of balls) {
    if (b.potted) continue;
    b.mesh.position.set(b.x, b.y, 0.01);
    b.mesh.scale.setScalar(1);
    b.shadow.position.set(b.x + 0.008, b.y - 0.008, 0.006);
  }
}

/* ================= física ================= */
function stepPhysics(dt) {
  const h = dt / SUB;
  for (let s = 0; s < SUB; s++) {
    for (const b of balls) {
      if (b.potted) continue;
      b.x += b.vx * h;
      b.y += b.vy * h;
      // atrito (exponencial + linear)
      let sp = Math.hypot(b.vx, b.vy);
      if (sp > 0) {
        const f = Math.exp(-1.05 * h);
        b.vx *= f; b.vy *= f;
        const lin = Math.max(0, 1 - (0.28 * h) / sp);
        b.vx *= lin; b.vy *= lin;
        sp = Math.hypot(b.vx, b.vy);
        if (sp < STOP_V) { b.vx = 0; b.vy = 0; }
      }
      // caçapas
      let sank = false;
      for (const p of POCKETS) {
        const dx = b.x - p.x, dy = b.y - p.y;
        if (dx * dx + dy * dy < p.r * p.r) { pot(b, p); sank = true; break; }
      }
      if (sank) continue;
      rails(b);
    }
    // colisão bola-bola
    for (let i = 0; i < balls.length; i++) {
      const a = balls[i];
      if (a.potted) continue;
      for (let j = i + 1; j < balls.length; j++) {
        const c = balls[j];
        if (c.potted) continue;
        collide(a, c);
      }
    }
  }
}

function rails(b) {
  const L = -TW / 2 + R, Rt = TW / 2 - R, B = -TH / 2 + R, T = TH / 2 - R;
  const nearCornerY = Math.abs(b.y) > TH / 2 - MOUTH;
  if (b.x < L && !nearCornerY) {
    b.x = L;
    if (b.vx < 0) { sfx.cushion(-b.vx); b.vx = -b.vx * REST; }
  } else if (b.x > Rt && !nearCornerY) {
    b.x = Rt;
    if (b.vx > 0) { sfx.cushion(b.vx); b.vx = -b.vx * REST; }
  }
  const inSide = Math.abs(b.x) < SMOUTH;
  const inCornerX = Math.abs(b.x) > TW / 2 - MOUTH;
  if (b.y < B && !inSide && !inCornerX) {
    b.y = B;
    if (b.vy < 0) { sfx.cushion(-b.vy); b.vy = -b.vy * REST; }
  } else if (b.y > T && !inSide && !inCornerX) {
    b.y = T;
    if (b.vy > 0) { sfx.cushion(b.vy); b.vy = -b.vy * REST; }
  }
  // trava nas "mandíbulas" das caçapas (evita escape sem queda)
  const CX = TW / 2 + CLAMP, CY = TH / 2 + CLAMP;
  if (b.x < -CX) { b.x = -CX; b.vx = Math.abs(b.vx) * 0.5; }
  else if (b.x > CX) { b.x = CX; b.vx = -Math.abs(b.vx) * 0.5; }
  if (b.y < -CY - 0.012) { b.y = -CY - 0.012; b.vy = Math.abs(b.vy) * 0.5; }
  else if (b.y > CY + 0.012) { b.y = CY + 0.012; b.vy = -Math.abs(b.vy) * 0.5; }
}

function collide(a, c) {
  const dx = c.x - a.x, dy = c.y - a.y;
  const min = 2 * R;
  const d2 = dx * dx + dy * dy;
  if (d2 >= min * min || d2 === 0) return;
  const d = Math.sqrt(d2), nx = dx / d, ny = dy / d;
  const ov = (min - d) / 2 + 0.0002;
  a.x -= nx * ov; a.y -= ny * ov;
  c.x += nx * ov; c.y += ny * ov;
  const rel = (a.vx - c.vx) * nx + (a.vy - c.vy) * ny;
  if (rel <= 0) return;
  const j = ((1 + BREST) * rel) / 2;
  a.vx -= j * nx; a.vy -= j * ny;
  c.vx += j * nx; c.vy += j * ny;
  sfx.click(rel);
  if (rel > 1.7) burst((a.x + c.x) / 2, (a.y + c.y) / 2, 0xffffff, 5, 0.5 + rel * 0.25, 0.22, 0.6);
}

/* ================= efeitos: partículas ================= */
const MAXP = 320;
const parts = [];
for (let i = 0; i < MAXP; i++) {
  const m = new THREE.SpriteMaterial({ map: dotTex, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false });
  const s = new THREE.Sprite(m);
  s.visible = false;
  scene.add(s);
  parts.push({ s, vx: 0, vy: 0, life: 0, maxLife: 1, size: 1, active: false });
}
let partIdx = 0;

function burst(x, y, color, count, speed, life, size = 1) {
  for (let i = 0; i < count; i++) {
    const p = parts[partIdx];
    partIdx = (partIdx + 1) % MAXP;
    const a = Math.random() * Math.PI * 2;
    const sp = speed * (0.25 + Math.random() * 0.9);
    p.active = true;
    p.life = p.maxLife = life * (0.55 + Math.random() * 0.75);
    p.vx = Math.cos(a) * sp;
    p.vy = Math.sin(a) * sp;
    p.size = size * (0.5 + Math.random());
    p.s.material.color.set(color);
    p.s.material.opacity = 1;
    p.s.position.set(x, y, 0.03);
    p.s.visible = true;
  }
}

function updateParts(dt) {
  for (const p of parts) {
    if (!p.active) continue;
    p.life -= dt;
    if (p.life <= 0) { p.active = false; p.s.visible = false; continue; }
    p.s.position.x += p.vx * dt;
    p.s.position.y += p.vy * dt;
    const f = Math.exp(-2.6 * dt);
    p.vx *= f; p.vy *= f;
    const k = p.life / p.maxLife;
    p.s.material.opacity = k;
    const sc = 0.028 * p.size * (0.4 + 0.6 * k);
    p.s.scale.set(sc, sc, 1);
  }
}

/* ================= efeitos: flash na caçapa ================= */
const flashes = [];
const flashGeo = new THREE.RingGeometry(0.8, 1.0, 32);
for (let i = 0; i < 6; i++) {
  const m = new THREE.Mesh(flashGeo, new THREE.MeshBasicMaterial({
    color: 0xffffff, transparent: true, opacity: 0,
    blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
  }));
  m.visible = false;
  scene.add(m);
  flashes.push({ m, t: -1, r: 0.08 });
}
let flashIdx = 0;

function ringFlash(p) {
  const f = flashes[flashIdx];
  flashIdx = (flashIdx + 1) % flashes.length;
  f.t = 0; f.r = p.r;
  f.m.visible = true;
  f.m.position.set(p.x, p.y, 0.025);
  f.m.material.color.set(p.corner ? 0xff2bd6 : 0x00f0ff);
}

function updateFlashes(dt) {
  for (const f of flashes) {
    if (f.t < 0) continue;
    f.t += dt;
    const k = f.t / 0.38;
    if (k >= 1) { f.t = -1; f.m.visible = false; continue; }
    const sc = f.r * (1 + k * 1.8);
    f.m.scale.set(sc, sc, 1);
    f.m.material.opacity = 0.9 * (1 - k);
  }
}

/* ================= efeitos: texto flutuante ================= */
const texts = [];
function floatText(str, x, y, color) {
  const c = document.createElement('canvas');
  c.width = 512; c.height = 128;
  const g = c.getContext('2d');
  g.font = '44px "Press Start 2P", monospace';
  g.textAlign = 'center'; g.textBaseline = 'middle';
  g.shadowColor = color; g.shadowBlur = 12;
  g.fillStyle = color;
  g.fillText(str, 256, 64);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false });
  const s = new THREE.Sprite(mat);
  s.position.set(x, y, 0.05);
  s.scale.set(0.62, 0.155, 1);
  scene.add(s);
  texts.push({ s, tex, mat, t: 0 });
}

function updateTexts(dt) {
  for (let i = texts.length - 1; i >= 0; i--) {
    const t = texts[i];
    t.t += dt;
    const k = t.t / 1.0;
    if (k >= 1) {
      scene.remove(t.s); t.tex.dispose(); t.mat.dispose();
      texts.splice(i, 1);
      continue;
    }
    t.s.position.y += dt * 0.1;
    t.s.material.opacity = k < 0.6 ? 1 : 1 - (k - 0.6) / 0.4;
  }
}

/* ================= shake ================= */
let shakeAmp = 0;
function addShake(a) { shakeAmp = Math.min(0.06, shakeAmp + a); }

/* ================= áudio chiptune ================= */
let AC = null, master = null, muted = false;

function initAudio() {
  if (AC) return;
  try {
    AC = new (window.AudioContext || window.webkitAudioContext)();
    master = AC.createGain();
    master.gain.value = 0.5;
    master.connect(AC.destination);
  } catch (e) { /* sem áudio */ }
}

function blip(f, dur, type, vol, slide) {
  if (!AC || muted) return;
  const t0 = AC.currentTime;
  const o = AC.createOscillator(), g = AC.createGain();
  o.type = type;
  o.frequency.setValueAtTime(f, t0);
  if (slide) o.frequency.exponentialRampToValueAtTime(Math.max(30, slide), t0 + dur);
  g.gain.setValueAtTime(vol, t0);
  g.gain.exponentialRampToValueAtTime(0.0008, t0 + dur);
  o.connect(g); g.connect(master);
  o.start(t0); o.stop(t0 + dur + 0.02);
}

function noiseBurst(dur, vol, freq) {
  if (!AC || muted) return;
  const t0 = AC.currentTime;
  const len = Math.max(1, (dur * AC.sampleRate) | 0);
  const buf = AC.createBuffer(1, len, AC.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
  const src = AC.createBufferSource(); src.buffer = buf;
  const f = AC.createBiquadFilter(); f.type = 'lowpass'; f.frequency.value = freq;
  const g = AC.createGain();
  g.gain.setValueAtTime(vol, t0);
  g.gain.exponentialRampToValueAtTime(0.0008, t0 + dur);
  src.connect(f); f.connect(g); g.connect(master);
  src.start(t0);
}

let lastClick = 0, lastCush = 0;
const sfx = {
  cue(p) { noiseBurst(0.05, 0.10 + 0.30 * p, 2600); blip(150 + 160 * p, 0.07, 'square', 0.10 + 0.16 * p); },
  click(rel) {
    const n = performance.now();
    if (n - lastClick < 30) return;
    lastClick = n;
    blip(650 + rel * 220, 0.035, 'square', Math.min(0.28, 0.05 + rel * 0.09));
  },
  cushion(rel) {
    const n = performance.now();
    if (n - lastCush < 40) return;
    lastCush = n;
    blip(110 + rel * 25, 0.07, 'triangle', Math.min(0.22, 0.04 + rel * 0.05));
  },
  pocket() {
    blip(587, 0.09, 'square', 0.20);
    setTimeout(() => blip(392, 0.13, 'square', 0.20), 70);
    setTimeout(() => noiseBurst(0.14, 0.22, 800), 50);
  },
  foul() { blip(160, 0.4, 'sawtooth', 0.16, 70); },
  win() { [523, 659, 784, 1046, 1318, 1568].forEach((f, i) => setTimeout(() => blip(f, 0.15, 'square', 0.18), i * 100)); },
};

/* ================= estado do jogo ================= */
let state = 'title'; // title | aim | charging | rolling | win
let aimAngle = 0;
let power = 0, chargeT = 0;
let score = 0, shots = 0, pottedThisShot = 0;
let startTime = 0, finalTime = 0, lastSec = -1;
let strikeAnim = null;

// modos: free (livre) | story (campanha) | versus (2 jogadores)
let mode = 'free';
let turn = 0;               // 0 = P1 / você — 1 = P2
let p1Pots = 0, p2Pots = 0;
let stage = 0;              // estágio atual do modo história
let chances = 0;            // chances restantes (história)
let streak = 0;             // encaçapamentos seguidos na ordem (história)
let totalScore = 0;         // pontos acumulados na campanha
let roundNextFn = null;     // ação do botão do overlay de fim

const mouse = { x: 0, y: 0 };

/* ================= HUD ================= */
const scorepill = document.getElementById('scorepill');
const scorelabel = document.getElementById('scorelabel');
const scoreEl = document.getElementById('score');
const metapill = document.getElementById('metapill');
const metaEl = document.getElementById('meta');
const chancepill = document.getElementById('chancepill');
const chancesEl = document.getElementById('chances');
const targetpill = document.getElementById('targetpill');
const targetEl = document.getElementById('target');
const shotspill = document.getElementById('shotspill');
const shotsEl = document.getElementById('shots');
const timepill = document.getElementById('timepill');
const timeEl = document.getElementById('time');
const leftEl = document.getElementById('left');
const p1pill = document.getElementById('p1pill');
const p1potsEl = document.getElementById('p1pots');
const p2pill = document.getElementById('p2pill');
const p2potsEl = document.getElementById('p2pots');
const turnpill = document.getElementById('turnpill');
const turnnameEl = document.getElementById('turnname');
const powerfill = document.getElementById('powerfill');
const powern = document.getElementById('powern');
const msgEl = document.getElementById('msg');
let msgTimer = null;

function updateHUD() {
  const free = mode === 'free', story = mode === 'story', versus = mode === 'versus';
  scorepill.style.display = versus ? 'none' : '';
  scorelabel.textContent = story ? 'PONTOS' : 'SCORE';
  scoreEl.textContent = score;
  metapill.style.display = story ? '' : 'none';
  if (story) metaEl.textContent = STAGES[stage].meta;
  chancepill.style.display = story ? '' : 'none';
  chancesEl.textContent = chances;
  targetpill.style.display = story ? '' : 'none';
  if (story) {
    const t = currentTarget();
    targetEl.textContent = t === Infinity ? '—' : t;
  }
  shotspill.style.display = free ? '' : 'none';
  shotsEl.textContent = shots;
  timepill.style.display = free || story ? '' : 'none';
  p1pill.style.display = versus ? '' : 'none';
  p2pill.style.display = versus ? '' : 'none';
  p1potsEl.textContent = p1Pots;
  p2potsEl.textContent = p2Pots;
  turnpill.style.display = versus ? '' : 'none';
  turnnameEl.textContent = 'J' + (turn + 1);
  leftEl.textContent = balls.filter(b => b.n > 0 && !b.potted).length;
}

function fmt(s) {
  const m = Math.floor(s / 60);
  return m + ':' + String(Math.floor(s % 60)).padStart(2, '0');
}

function showMsg(text, color = '#ffe600', dur = 1800) {
  msgEl.textContent = text;
  msgEl.style.color = color;
  msgEl.classList.remove('show');
  void msgEl.offsetWidth;
  msgEl.classList.add('show');
  clearTimeout(msgTimer);
  msgTimer = setTimeout(() => msgEl.classList.remove('show'), dur);
}

/* ================= taco ================= */
const stickGroup = new THREE.Group();
const stickSlide = new THREE.Group();
stickGroup.add(stickSlide);

// madeira procedural p/ cabo do taco (256x512, grão + verniz + brilho)
const woodTex = woodTexture();

const shaftGeo = new THREE.CylinderGeometry(0.006, 0.0115, 0.52, 16);
shaftGeo.rotateZ(Math.PI / 2);
shaftGeo.translate(0.26, 0, 0); // ponta fina em x=0, cabo grosso em x=+0.52
const shaft = new THREE.Mesh(shaftGeo, new THREE.MeshBasicMaterial({ map: woodTex }));
stickSlide.add(shaft);

const ringGeo = new THREE.TorusGeometry(0.0118, 0.0032, 8, 28);
for (const rx of [0.15, 0.24, 0.33]) {
  const m = new THREE.Mesh(ringGeo, new THREE.MeshBasicMaterial({ color: 0x00f0ff }));
  m.rotation.y = Math.PI / 2;
  m.position.x = rx;
  stickSlide.add(m);
}
const tip = new THREE.Mesh(new THREE.SphereGeometry(0.0085, 12, 8), new THREE.MeshBasicMaterial({ color: 0xff2bd6 }));
tip.position.x = 0.004;
stickSlide.add(tip);
const butt = new THREE.Mesh(new THREE.CylinderGeometry(0.0145, 0.0145, 0.04, 16), new THREE.MeshBasicMaterial({ color: 0xff2bd6 }));
butt.rotation.z = Math.PI / 2;
butt.position.x = 0.52;
stickSlide.add(butt);

stickGroup.position.z = 0.02;
stickGroup.visible = false;
scene.add(stickGroup);

/* ================= mira (linha + ghost + direção alvo) ================= */
const aimGroup = new THREE.Group();
aimGroup.position.z = 0.012;
scene.add(aimGroup);

const aimGlow = new THREE.Mesh(
  new THREE.PlaneGeometry(1, 1),
  new THREE.MeshBasicMaterial({ color: 0x00f0ff, transparent: true, opacity: 0.16, blending: THREE.AdditiveBlending, depthWrite: false })
);
aimGlow.position.z = -0.001;
aimGroup.add(aimGlow);

// faixa de dash por textura (nítida) no lugar da linha 1px
const DASH_PERIOD = 0.058;        // dash+gap em unidades de mundo (ritmo do antigo LineDashedMaterial)
const STRIP_H = 0.014;            // espessura da faixa
const dashTex = dashTexture();
const aimStripGeo = new THREE.PlaneGeometry(1, 1);
aimStripGeo.translate(0.5, 0, 0); // plano estende de x=0 a x=1 (borda esquerda na origem)
const aimStrip = new THREE.Mesh(
  aimStripGeo,
  new THREE.MeshBasicMaterial({ map: dashTex, color: 0x9ffcff, transparent: true, depthWrite: false })
);
aimStrip.position.z = 0.001;
aimGroup.add(aimStrip);

const ghostRing = new THREE.Mesh(
  new THREE.RingGeometry(R * 0.72, R * 1.02, 26),
  new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.9, side: THREE.DoubleSide })
);
ghostRing.position.z = 0.001;
ghostRing.visible = false;
aimGroup.add(ghostRing);

const targetLine = new THREE.Line(
  new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
  new THREE.LineBasicMaterial({ color: 0x00ff88, transparent: true, opacity: 1 })
);
targetLine.position.z = 0.001;
targetLine.visible = false;
aimGroup.add(targetLine);

const arrowGeo = new THREE.ConeGeometry(0.02, 0.06, 3);
arrowGeo.rotateZ(-Math.PI / 2); // aponta para +x
const arrow = new THREE.Mesh(arrowGeo, new THREE.MeshBasicMaterial({ color: 0x00ff88 }));
arrow.position.z = 0.001;
arrow.visible = false;
aimGroup.add(arrow);

// anel pulsante sobre a bola-alvo (modo história)
const targetRing = new THREE.Mesh(
  new THREE.RingGeometry(R * 1.2, R * 1.5, 26),
  new THREE.MeshBasicMaterial({ color: 0xff2bd6, transparent: true, opacity: 0.9, side: THREE.DoubleSide })
);
targetRing.position.z = 0.005; // abaixo da bola (0.01) — o anel é maior que a bola, não cobre nada
targetRing.visible = false;
scene.add(targetRing);

function currentTarget() {
  let t = Infinity;
  for (const b of balls) if (!b.potted && b.n > 0 && b.n < t) t = b.n;
  return t;
}

function updateAimVisuals() {
  const ox = cue.x, oy = cue.y;
  const dx = Math.cos(aimAngle), dy = Math.sin(aimAngle);
  let bestT = Infinity, hitBall = null;
  for (const b of balls) {
    if (b.potted || b === cue) continue;
    const px = ox - b.x, py = oy - b.y;
    const bq = px * dx + py * dy;
    const cc = px * px + py * py - 4 * R * R;
    const disc = bq * bq - cc;
    if (disc < 0) continue;
    const t = -bq - Math.sqrt(disc);
    if (t > 0.0001 && t < bestT) { bestT = t; hitBall = b; }
  }
  let tRail = Infinity;
  if (dx > 1e-9) tRail = (TW / 2 - ox) / dx;
  else if (dx < -1e-9) tRail = (-TW / 2 - ox) / dx;
  if (dy > 1e-9) tRail = Math.min(tRail, (TH / 2 - oy) / dy);
  else if (dy < -1e-9) tRail = Math.min(tRail, (-TH / 2 - oy) / dy);
  if (tRail < 0) tRail = 0;
  if (tRail < bestT) { bestT = tRail; hitBall = null; }
  bestT = Math.min(bestT, 4);

  const ex = ox + dx * bestT, ey = oy + dy * bestT;
  const len = Math.max(0.001, bestT);
  aimStrip.position.set(ox, oy, 0.001);
  aimStrip.rotation.z = aimAngle;
  aimStrip.scale.set(len, STRIP_H, 1);
  dashTex.repeat.x = len / DASH_PERIOD;

  aimGlow.position.set((ox + ex) / 2, (oy + ey) / 2, -0.001);
  aimGlow.rotation.z = aimAngle;
  aimGlow.scale.set(Math.max(0.01, bestT), 0.022, 1);

  if (hitBall) {
    ghostRing.visible = true;
    ghostRing.position.set(ex, ey, 0.001);
    const tx = hitBall.x - ex, ty = hitBall.y - ey;
    const tl = Math.hypot(tx, ty) || 1;
    const nx = tx / tl, ny = ty / tl;
    const tpos = targetLine.geometry.attributes.position;
    tpos.setXYZ(0, hitBall.x + nx * R * 1.1, hitBall.y + ny * R * 1.1, 0);
    tpos.setXYZ(1, hitBall.x + nx * (R + 0.20), hitBall.y + ny * (R + 0.20), 0);
    tpos.needsUpdate = true;
    targetLine.visible = true;
    arrow.visible = true;
    arrow.position.set(hitBall.x + nx * (R + 0.22), hitBall.y + ny * (R + 0.22), 0.001);
    arrow.rotation.z = Math.atan2(ny, nx);
  } else {
    ghostRing.visible = false;
    targetLine.visible = false;
    arrow.visible = false;
  }
}

/* ================= encaixar bola na caçapa ================= */
function pot(b, p) {
  // valida a ordem ANTES de marcar como encaçapada (no modo história)
  const wasTarget = mode === 'story' ? b.n === currentTarget() : false;
  b.potted = true;
  b.sinkT = 0;
  b.px = p.x; b.py = p.y;
  b.cx = b.x; b.cy = b.y;
  pottedThisShot++;
  burst(p.x, p.y, b.colorHex, 30, 1.5, 0.55, 1);
  burst(p.x, p.y, 0x00f0ff, 12, 0.9, 0.4, 0.7);
  ringFlash(p);
  addShake(0.028);
  sfx.pocket();
  if (b.n === 0) {
    // bola branca na caçapa: penalidade no fim da tacada
    return;
  }
  if (mode === 'story') {
    if (wasTarget) {
      streak++;
      const pts = 100 + 50 * (streak - 1);
      score += pts;
      floatText('+' + pts, p.x, p.y, '#ffe600');
      if (streak >= 3) floatText('SEQUÊNCIA x' + streak + '!', p.x, p.y - 0.12, '#ff2bd6');
    } else {
      // bola fora de ordem: perde chance (estilo Side Pocket)
      streak = 0;
      chances--;
      score = Math.max(0, score - 50);
      floatText('FORA DE ORDEM!', p.x, p.y, '#ff3355');
      sfx.foul();
      addShake(0.04);
    }
    updateHUD();
    return;
  }
  if (mode === 'versus') {
    if (turn === 0) p1Pots++; else p2Pots++;
    updateHUD();
    return;
  }
  const pts = 100 * pottedThisShot;
  score += pts;
  floatText('+' + pts, p.x, p.y, '#ffe600');
  if (pottedThisShot >= 2) floatText('COMBO x' + pottedThisShot + '!', p.x, p.y - 0.12, '#ff2bd6');
  updateHUD();
}

function respawnCue() {
  cue.potted = false;
  cue.sinkT = -1;
  cue.vx = 0; cue.vy = 0;
  cue.mesh.visible = true;
  cue.shadow.visible = true;
  cue.mesh.scale.setScalar(1);
  const free = (x, y) => balls.every(b =>
    b === cue || b.potted || (b.x - x) * (b.x - x) + (b.y - y) * (b.y - y) > (2.2 * R) * (2.2 * R)
  );
  let x = -TW / 4, y = 0;
  if (!free(x, y)) {
    outer:
    for (let ring = 1; ring < 20; ring++) {
      for (let a = 0; a < 12; a++) {
        const ang = (a / 12) * Math.PI * 2;
        const nx = -TW / 4 + Math.cos(ang) * ring * 0.06;
        const ny = Math.sin(ang) * ring * 0.06;
        if (free(nx, ny)) { x = nx; y = ny; break outer; }
      }
    }
  }
  cue.x = x; cue.y = y;
}

/* ================= fluxo de tacadas ================= */
function shoot() {
  if (cue.potted) return;
  const v = (0.22 + 0.78 * power) * MAX_V;
  cue.vx = Math.cos(aimAngle) * v;
  cue.vy = Math.sin(aimAngle) * v;
  shots++;
  pottedThisShot = 0;
  state = 'rolling';
  setBallNumbers(false);   // números somem enquanto as bolas rolam
  sfx.cue(power);
  strikeAnim = { t: 0, from: 0.05 + power * 0.17 };
  stickGroup.visible = true;
  if (!startTime) startTime = performance.now();
  updateHUD();
}

function endShot() {
  setBallNumbers(true);    // números voltam ao fim da tacada
  const remaining = balls.filter(b => b.n > 0 && !b.potted).length;

  if (mode === 'free') {
    if (remaining === 0) { winGame(); return; }
    if (cue.potted) {
      score = Math.max(0, score - 150);
      showMsg('FULFO! A BRANCA CAIU NA CAÇAPA', '#ff3355');
      sfx.foul();
      respawnCue();
    }
    pottedThisShot = 0;
    state = 'aim';
    updateHUD();
    return;
  }

  if (mode === 'story') {
    if (cue.potted) {
      sfx.foul();
      chances--;
      streak = 0;
      respawnCue();
    } else if (pottedThisShot === 0) {
      chances--;   // errou: perde uma chance (estilo Side Pocket)
      streak = 0;
    }
    pottedThisShot = 0;
    updateHUD();
    if (chances <= 0) { failStage('CHANCES ESGOTADAS!'); return; }
    if (remaining === 0) { clearStage(); return; }
    state = 'aim';
    return;
  }

  // --- versus (2 jogadores) ---
  if (cue.potted) {
    sfx.foul();
    respawnCue();
    turn = 1 - turn;
    showMsg('FULFO! VEZ DO JOGADOR ' + (turn + 1), '#ff3355');
  } else if (pottedThisShot === 0) {
    turn = 1 - turn;
    showMsg('VEZ DO JOGADOR ' + (turn + 1), turn === 0 ? '#00f0ff' : '#ff2bd6', 1200);
  }
  pottedThisShot = 0;
  if (remaining === 0) { endMatch(); return; }
  state = 'aim';
  updateHUD();
}

function celebrate() {
  const conf = [0xff2bd6, 0x00f0ff, 0xffe600, 0x00ff88];
  for (let i = 0; i < 6; i++) {
    setTimeout(() => burst((Math.random() - 0.5) * 1.5, (Math.random() - 0.5) * 0.8, conf[i % 4], 24, 1.6, 0.8, 1.2), i * 140);
  }
}

function winGame() {
  state = 'win';
  finalTime = startTime ? (performance.now() - startTime) / 1000 : 0;
  score += 1000;
  updateHUD();
  document.getElementById('stTime').textContent = fmt(finalTime);
  document.getElementById('stShots').textContent = shots;
  document.getElementById('stScore').textContent = score;
  document.getElementById('winov').classList.remove('hidden');
  sfx.win();
  celebrate();
}

/* ================= modo história (campanha) ================= */
function showRoundOverlay(title, color, sub, stats, btnLabel, fn) {
  const t = document.getElementById('roundTitle');
  t.textContent = title;
  t.style.color = color;
  t.style.textShadow = '0 0 18px ' + color + ', 4px 4px 0 #000';
  document.getElementById('roundSub').textContent = sub;
  document.getElementById('roundStats').innerHTML = stats;
  document.getElementById('btnRoundNext').innerHTML = btnLabel;
  roundNextFn = fn;
  document.getElementById('roundov').classList.remove('hidden');
}

function startStage(i) {
  stage = i;
  const cfg = STAGES[stage];
  freshTable(cfg.balls);
  chances = cfg.chances;
  streak = 0;
  updateHUD();
  showMsg('ESTÁGIO ' + (stage + 1) + ' — ' + cfg.name, '#ffe600', 2100);
  setTimeout(() => {
    if (mode === 'story' && state === 'aim') {
      showMsg('ENFIE NA ORDEM — COMECE PELA ' + currentTarget(), '#00f0ff', 2200);
    }
  }, 2200);
}

function clearStage() {
  state = 'win';
  const cfg = STAGES[stage];
  const bonus = 500 + 100 * chances;
  const finalScore = score + bonus;
  const pass = finalScore >= cfg.meta;
  if (!pass) {
    sfx.foul();
    showRoundOverlay('PONTOS INSUFICIENTES', '#ff3355',
      'VOCÊ FEZ ' + finalScore + ' — A META ERA ' + cfg.meta,
      'ESTÁGIO <b>' + (stage + 1) + '</b> · ' + cfg.name + '<br>BÔNUS DE MESA <b>+' + bonus + '</b>',
      'TENTAR DE NOVO', () => startStage(stage));
    return;
  }
  score = finalScore;
  totalScore += finalScore;
  updateHUD();
  sfx.win();
  celebrate();
  if (stage >= STAGES.length - 1) {
    showRoundOverlay('CAMPEÃO!', '#00ff88',
      'VOCÊ VENCEU O MODO HISTÓRIA!',
      'PONTOS TOTAIS <b>' + totalScore + '</b><br>ESTÁGIOS VENCIDOS <b>6 / 6</b>',
      'JOGAR DE NOVO', () => { stage = 0; totalScore = 0; startStage(0); });
  } else {
    showRoundOverlay('ESTÁGIO VENCIDO!', '#00ff88',
      'PRÓXIMO: ' + STAGES[stage + 1].name,
      'PONTOS <b>' + finalScore + '</b> / META ' + cfg.meta + '<br>CHANCES RESTANTES <b>' + chances + '</b> (BÔNUS +' + bonus + ')',
      'PRÓXIMO ESTÁGIO &#9654;', () => startStage(stage + 1));
  }
}

function failStage(reason) {
  state = 'win';
  sfx.foul();
  const cfg = STAGES[stage];
  const done = cfg.balls - balls.filter(b => b.n > 0 && !b.potted).length;
  showRoundOverlay(reason, '#ff3355',
    'ESTÁGIO ' + (stage + 1) + ' — ' + cfg.name,
    'BOLAS ENFIADAS <b>' + done + '</b> / ' + cfg.balls + '<br>META <b>' + cfg.meta + '</b> PONTOS',
    'TENTAR DE NOVO', () => startStage(stage));
  updateHUD();
}

function endMatch() {
  state = 'win';
  updateHUD();
  if (p1Pots === p2Pots) {
    sfx.foul();
    showRoundOverlay('EMPATE!', '#ffe600', 'NINGUÉM VENCEU — REVANCHE?',
      'PLACAR <b>' + p1Pots + ' x ' + p2Pots + '</b>',
      'REVANCHE', () => startVersus());
  } else {
    const p1w = p1Pots > p2Pots;
    sfx.win();
    celebrate();
    showRoundOverlay('JOGADOR ' + (p1w ? 1 : 2) + ' VENCEU!', p1w ? '#00f0ff' : '#ff2bd6',
      'FIM DE PARTIDA',
      'PLACAR <b>' + p1Pots + ' x ' + p2Pots + '</b>',
      'REVANCHE', () => startVersus());
  }
}

/* ================= fluxo de partidas ================= */
function freshTable(count) {
  rack(count);
  score = 0; shots = 0; pottedThisShot = 0;
  startTime = performance.now();
  finalTime = 0; lastSec = -1;
  strikeAnim = null;
  power = 0; chargeT = 0;
  powerfill.style.width = '0%';
  powern.textContent = '0%';
  document.getElementById('winov').classList.add('hidden');
  document.getElementById('roundov').classList.add('hidden');
  state = 'aim';
}

function resetGame() {
  freshTable(15);
  turn = 0; p1Pots = 0; p2Pots = 0;
  chances = 0; streak = 0;
  updateHUD();
}

function startVersus() {
  freshTable(15);
  turn = 0; p1Pots = 0; p2Pots = 0;
  chances = 0; streak = 0;
  updateHUD();
  showMsg('JOGADOR 1 COMEÇA!', '#00f0ff');
}

function startMode(m) {
  initAudio();
  if (AC && AC.state === 'suspended') AC.resume();
  document.getElementById('menu').classList.add('hidden');
  mode = m;
  if (m === 'story') { stage = 0; totalScore = 0; startStage(0); }
  else if (m === 'versus') { startVersus(); }
  else { resetGame(); showMsg('BREAK!', '#00f0ff'); }
}

function restart() {
  if (mode === 'story') startStage(stage);
  else if (mode === 'versus') startVersus();
  else { resetGame(); showMsg('NOVA PARTIDA', '#00f0ff'); }
}

/* ================= menu ================= */
const menuEl = document.getElementById('menu');
const menuBtns = Array.from(document.querySelectorAll('.mbtn[data-mode]'));
const modehintEl = document.getElementById('modehint');
const MODE_HINTS = {
  free: 'ENFIE TODAS AS BOLAS. PONTOS, TACADAS E TEMPO CONTAM.',
  story: 'CAMPANHA TIPO SIDE POCKET: 6 ESTÁGIOS, BOLAS EM ORDEM E CHANCES LIMITADAS.',
  versus: 'DOIS JOGADORES NA MESMA TELA. QUEM ENFIOU MAIS BOLAS VENCE.',
};
let menuSel = 0;

function selectMenu(i) {
  menuSel = (i + menuBtns.length) % menuBtns.length;
  menuBtns.forEach((b, j) => b.classList.toggle('sel', j === menuSel));
  modehintEl.textContent = MODE_HINTS[menuBtns[menuSel].dataset.mode];
}

function showMenu() {
  state = 'title';
  document.getElementById('winov').classList.add('hidden');
  document.getElementById('roundov').classList.add('hidden');
  menuEl.classList.remove('hidden');
  aimGroup.visible = false;
  stickGroup.visible = false;
  targetRing.visible = false;
  selectMenu(menuSel);
}

menuBtns.forEach((b, i) => {
  b.addEventListener('click', () => startMode(b.dataset.mode));
  b.addEventListener('mouseenter', () => selectMenu(i));
});
document.getElementById('btnRestart').addEventListener('click', restart);
document.getElementById('btnWinMenu').addEventListener('click', showMenu);
document.getElementById('btnRoundNext').addEventListener('click', () => { if (roundNextFn) roundNextFn(); });
document.getElementById('btnRoundMenu').addEventListener('click', showMenu);

/* ================= input ================= */
function updateMouse(e) {
  const rect = renderer.domElement.getBoundingClientRect();
  const nx = ((e.clientX - rect.left) / rect.width) * 2 - 1;
  const ny = -(((e.clientY - rect.top) / rect.height) * 2 - 1);
  mouse.x = (nx * viewW) / 2;
  mouse.y = (ny * viewH) / 2;
}

addEventListener('pointermove', updateMouse);
addEventListener('pointerdown', (e) => {
  updateMouse(e);
  if (e.target !== renderer.domElement) return;
  if (state === 'aim') { state = 'charging'; chargeT = 0; power = 0; }
});
addEventListener('pointerup', () => {
  if (state === 'charging') shoot();
});
addEventListener('blur', () => {
  if (state === 'charging') shoot();
});
addEventListener('contextmenu', (e) => e.preventDefault());

const muteBtn = document.getElementById('muteBtn');
function toggleMute() {
  muted = !muted;
  muteBtn.textContent = muted ? 'SOM: OFF' : 'SOM: ON';
}
muteBtn.addEventListener('click', toggleMute);

addEventListener('keydown', (e) => {
  if (!menuEl.classList.contains('hidden')) {
    if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') { selectMenu(menuSel - 1); e.preventDefault(); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowRight') { selectMenu(menuSel + 1); e.preventDefault(); }
    else if (e.key === 'Enter') startMode(menuBtns[menuSel].dataset.mode);
    return;
  }
  if (e.key === 'm' || e.key === 'M') toggleMute();
  if (e.key === 'Escape') { showMenu(); return; }
  if ((e.key === 'r' || e.key === 'R') && state !== 'title') restart();
});

/* ================= loop principal ================= */
rack();
updateHUD();

// hook de debug/testes
window.__sinuca = {
  get state() { return state; },
  get mode() { return mode; },
  get score() { return score; },
  get chances() { return chances; },
  get turn() { return turn; },
  balls: () => balls.map(b => ({ n: b.n, x: b.x, y: b.y, potted: b.potted })),
  start: (m) => startMode(m),
  potBall: (n) => { const b = balls.find(x => x.n === n && !x.potted); if (b) pot(b, POCKETS[0]); },
  potTest: () => { const b = balls.find(x => x.n === 1 && !x.potted); if (b) pot(b, POCKETS[0]); },
  potAll: () => { for (const b of balls) if (b.n > 0 && !b.potted) pot(b, POCKETS[0]); },
  forceEnd: () => endShot(),
};

let last = performance.now();
let frameCount = 0;

function loop(now) {
  requestAnimationFrame(loop);
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  frameCount++;

  if (state === 'rolling') stepPhysics(dt);

  // carregamento de força (sobe e desce)
  if (state === 'charging') {
    chargeT += dt;
    const cycle = 1.1;
    const t = chargeT % (cycle * 2);
    power = t < cycle ? t / cycle : (cycle * 2 - t) / cycle;
    powerfill.style.width = (power * 100).toFixed(0) + '%';
    powern.textContent = Math.round(power * 100) + '%';
  }

  // mira + taco
  if ((state === 'aim' || state === 'charging') && cue && !cue.potted) {
    const dx = mouse.x - cue.x, dy = mouse.y - cue.y;
    if (dx * dx + dy * dy > 1e-8) aimAngle = Math.atan2(dy, dx);
    updateAimVisuals();
    aimGroup.visible = true;
    stickGroup.visible = true;
    stickGroup.position.set(cue.x, cue.y, 0.02);
    stickGroup.rotation.z = aimAngle + Math.PI;
    stickSlide.position.x = 0.05 + power * 0.17;
  } else {
    aimGroup.visible = false;
    if (!strikeAnim) stickGroup.visible = false;
  }

  // animação de tacada (taco avança e some)
  if (strikeAnim) {
    strikeAnim.t += dt;
    const k = Math.min(1, strikeAnim.t / 0.07);
    stickSlide.position.x = strikeAnim.from * (1 - k) + 0.004 * k;
    stickGroup.visible = true;
    if (k >= 1) { strikeAnim = null; stickGroup.visible = false; }
  }

  // animação de bola caindo na caçapa
  for (const b of balls) {
    if (!b.potted || b.sinkT < 0) continue;
    b.sinkT += dt;
    const k = Math.min(1, b.sinkT / 0.22);
    b.mesh.position.set(b.cx + (b.px - b.cx) * k, b.cy + (b.py - b.cy) * k, 0.01);
    b.mesh.scale.setScalar(Math.max(0.05, 1 - k));
    b.shadow.position.copy(b.mesh.position);
    if (k >= 1) { b.mesh.visible = false; b.shadow.visible = false; }
  }

  updateParts(dt);
  updateFlashes(dt);
  updateTexts(dt);

  // pulso dos anéis das caçapas
  const tt = now / 1000;
  for (let i = 0; i < pocketRings.length; i++) {
    const s = 1 + 0.07 * Math.sin(tt * 2.4 + i * 1.3);
    pocketRings[i].scale.set(s, s, 1);
    pocketRings[i].material.opacity = 0.65 + 0.3 * Math.sin(tt * 2.4 + i * 1.3);
  }

  // anel pulsante sobre a bola-alvo (modo história)
  if (mode === 'story' && state !== 'title') {
    const t = currentTarget();
    const tb = t === Infinity ? null : balls.find(b => b.n === t && !b.potted);
    if (tb) {
      targetRing.visible = true;
      targetRing.position.set(tb.x, tb.y, 0.005);
      const ps = 1 + 0.14 * Math.sin(tt * 6);
      targetRing.scale.set(ps, ps, 1);
    } else {
      targetRing.visible = false;
    }
  } else {
    targetRing.visible = false;
  }

  // rastro de velocidade
  if (state === 'rolling' && frameCount % 3 === 0) {
    for (const b of balls) {
      if (b.potted) continue;
      if (Math.hypot(b.vx, b.vy) > 2.1) burst(b.x, b.y, b.colorHex, 1, 0.02, 0.22, 0.5);
    }
  }

  // sincroniza bolas vivas
  syncMeshes();

  // fim da tacada?
  if (state === 'rolling') {
    let moving = false, sinking = false;
    for (const b of balls) {
      if (b.potted) { if (b.sinkT >= 0 && b.sinkT < 0.24) sinking = true; }
      else if (b.vx !== 0 || b.vy !== 0) { moving = true; }
    }
    if (!moving && !sinking) endShot();
  }

  // shake da câmera
  shakeAmp *= Math.exp(-7 * dt);
  if (shakeAmp > 0.0004) {
    camera.position.x = (Math.random() - 0.5) * 2 * shakeAmp;
    camera.position.y = (Math.random() - 0.5) * 2 * shakeAmp;
  } else {
    camera.position.x = 0;
    camera.position.y = 0;
  }

  // relógio
  if (startTime && state !== 'win') {
    const s = Math.floor((now - startTime) / 1000);
    if (s !== lastSec) { lastSec = s; timeEl.textContent = fmt(s); }
  }

  renderer.render(scene, camera);
}
requestAnimationFrame(loop);