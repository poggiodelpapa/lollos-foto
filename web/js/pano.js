// Vista panoramica: la foto torna a essere una scena attorno a chi guarda (WebGL, senza librerie).
//
// Due tipi di file:
// - con i dati nel file (GPano: Pixel 7a e precedenti): dicono quanta parte della sfera copre la foto;
// - senza (Pixel 9a, Redmi): panorama cilindrico. Il lato corto copre circa 59° (misurato confrontando i panorami
//   del Pixel 9a con foto normali degli stessi posti); il lato lungo si ricava da lì.
// Dove la foto non c'è, invece del nero, i suoi colori sfocati, con un passaggio graduale.
import { tr } from "./i18n.js";

const RAD = Math.PI / 180;
const SHORT = 59 * RAD;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

// Geometria: sweep = ampiezza lungo il lato in cui si è girato il telefono; lo/hi = angoli estremi dell'altro lato.
// vert = panorama verticale (il telefono si è mosso dal basso all'alto)
export function geometry(w, h, g) {
  if (g && g.full_w > 0 && g.full_h > 0) {
    const top = (0.5 - g.top / g.full_h) * Math.PI, v = (g.crop_h / g.full_h) * Math.PI;
    return { cyl: false, vert: false, sweep: Math.min(2 * Math.PI, (g.crop_w / g.full_w) * 2 * Math.PI), hi: top, lo: top - v };
  }
  if (g === undefined) { // dati GPano attesi ma non leggibili (disco scollegato): altezza tipica di quei file
    const v = 67 * RAD;
    return { cyl: false, vert: false, sweep: Math.min(2 * Math.PI, (v * w) / h), hi: v / 2, lo: -v / 2 };
  }
  const vert = h > w, long = Math.max(w, h), short = Math.min(w, h);
  const f = short / 2 / Math.tan(SHORT / 2); // pixel per radiante
  return { cyl: true, vert, sweep: Math.min(2 * Math.PI, long / f), hi: SHORT / 2, lo: -SHORT / 2 };
}

const VS = `#version 300 es
in vec2 p; out vec2 q; void main() { q = p; gl_Position = vec4(p, 0., 1.); }`;
const FS = `#version 300 es
precision highp float;
in vec2 q; out vec4 color;
uniform sampler2D photo, near, around;
uniform vec2 ext;          // tangenti di mezza vista (orizzontale, verticale)
uniform vec2 look;         // direzione: orizzontale, verticale
uniform float sweep, lo, hi, lod;
uniform bool cyl, vert, wrap;
const float PI = 3.14159265359;
void main() {
  vec3 d = normalize(vec3(q * ext, 1.));
  float c = cos(look.y), s = sin(look.y);
  d = vec3(d.x, d.y * c + d.z * s, d.z * c - d.y * s);
  c = cos(look.x); s = sin(look.x);
  d = vec3(d.x * c + d.z * s, d.y, d.z * c - d.x * s);
  // a = angolo lungo il panorama, b = angolo sull'altro lato
  float a = vert ? atan(-d.y, d.z) : atan(d.x, d.z);
  float b = asin(clamp(vert ? -d.x : d.y, -1., 1.));
  float u = a / sweep + .5;
  float v = cyl ? (tan(hi) - tan(clamp(b, -1.5, 1.5))) / (tan(hi) - tan(lo)) : (hi - b) / (hi - lo);
  // distanza dal bordo in radianti: positiva dentro la foto
  float edge = min(hi - b, b - lo);
  if (!wrap) edge = min(edge, (sweep * .5 - abs(a)) * max(cos(b), .2));
  // fuori dalla foto: prima una sfocatura leggera, che ne continua le forme, poi sempre più morbida
  vec2 s2 = vec2(a / (2. * PI) + .5, .5 - b / PI);
  vec3 back = mix(texture(near, s2).rgb, texture(around, s2).rgb, smoothstep(0., .3, -edge));
  back *= mix(1., .75, smoothstep(.05, .8, -edge));
  vec2 uv = clamp(vec2(wrap ? fract(u) : u, v), 0., 1.);
  vec3 img = textureLod(photo, vert ? uv.yx : uv, lod).rgb;
  color = vec4(mix(back, img, smoothstep(0., .075, edge)), 1.);
}`;

// I colori della foto stesi e sfocati su tutta la sfera: oltre i bordi la foto si specchia (sopra e sotto solo per un
// tratto, poi continua l'ultimo colore). R = raggio della sfocatura; un punto vale circa 0,7 gradi.
function surroundings(src, geo, colorSpace, R) {
  const W = 512, H = 256, sw = 512, sh = 128;
  const cv = Object.assign(document.createElement("canvas"), { width: sw, height: sh });
  const cx = cv.getContext("2d", { willReadFrequently: true, colorSpace });
  cx.imageSmoothingQuality = "high";
  if (geo.vert) { cx.setTransform(0, 1, 1, 0, 0, 0); cx.drawImage(src, 0, 0, sh, sw); }
  else cx.drawImage(src, 0, 0, sw, sh);
  const s = cx.getImageData(0, 0, sw, sh, { colorSpace }).data;
  let A = new Float32Array(W * H * 3), B = new Float32Array(W * H * 3);
  const full = geo.sweep > 2 * Math.PI - 0.02;
  for (let y = 0; y < H; y++) {
    const b = (0.5 - (y + 0.5) / H) * Math.PI;
    let v = (geo.hi - b) / (geo.hi - geo.lo);
    if (v < 0) v = Math.min(-v, 0.04); else if (v > 1) v = Math.max(2 - v, 0.96);
    const sy = Math.min(sh - 1, Math.floor(v * sh));
    for (let x = 0; x < W; x++) {
      let u = (((x + 0.5) / W - 0.5) * 2 * Math.PI) / geo.sweep + 0.5;
      if (full) u -= Math.floor(u);
      else { u = Math.abs(u) % 2; if (u > 1) u = 2 - u; }
      const k = (sy * sw + Math.min(sw - 1, Math.floor(u * sw))) * 4, o = (y * W + x) * 3;
      A[o] = s[k]; A[o + 1] = s[k + 1]; A[o + 2] = s[k + 2];
    }
  }
  // tre passate di media mobile = sfocatura morbida; verso i poli si allarga, perché lì i meridiani si stringono
  for (let pass = 0; pass < 3; pass++) {
    for (let y = 0; y < H; y++) {
      const b = (0.5 - (y + 0.5) / H) * Math.PI, r = Math.min(W / 2 - 1, Math.round(R / Math.max(Math.cos(b), 0.02)));
      for (let c = 0; c < 3; c++) {
        const at = (x) => A[(y * W + ((x + W) % W)) * 3 + c];
        let sum = 0;
        for (let x = -r; x <= r; x++) sum += at(x);
        for (let x = 0; x < W; x++) { B[(y * W + x) * 3 + c] = sum / (2 * r + 1); sum += at(x + r + 1) - at(x - r); }
      }
    }
    [A, B] = [B, A];
    for (let x = 0; x < W; x++) for (let c = 0; c < 3; c++) {
      const at = (y) => A[(clamp(y, 0, H - 1) * W + x) * 3 + c];
      let sum = 0;
      for (let y = -R; y <= R; y++) sum += at(y);
      for (let y = 0; y < H; y++) { B[(y * W + x) * 3 + c] = sum / (2 * R + 1); sum += at(y + R + 1) - at(y - R); }
    }
    [A, B] = [B, A];
  }
  const out = new Uint8Array(W * H * 4);
  for (let i = 0; i < W * H; i++) { out[i * 4] = A[i * 3]; out[i * 4 + 1] = A[i * 3 + 1]; out[i * 4 + 2] = A[i * 3 + 2]; out[i * 4 + 3] = 255; }
  return { W, H, data: out };
}

const loadImage = async (url) => { const im = new Image(); im.src = url; await im.decode(); return im; };

/** Apre la vista dentro `box`. `sources`: indirizzi dal più leggero al migliore. Restituisce { destroy } */
export function openPano(box, { sources, geo, onError }) {
  const canvas = document.createElement("canvas");
  canvas.className = "v-pano-canvas";
  box.append(canvas);
  const gl = canvas.getContext("webgl2", { alpha: false, antialias: false });
  let dead = false, raf = 0, ready = false, texW = 1;
  const fail = (e) => { if (!dead) onError?.(e); };
  if (!gl) { queueMicrotask(() => fail(new Error(tr("WebGL non disponibile")))); return { destroy() { dead = true; canvas.remove(); } }; }
  // stessi colori della foto normale anche sugli schermi ad ampia gamma
  const p3 = "unpackColorSpace" in gl && matchMedia("(color-gamut: p3)").matches;
  const colorSpace = p3 ? "display-p3" : "srgb";
  if (p3) { gl.drawingBufferColorSpace = colorSpace; gl.unpackColorSpace = colorSpace; }

  const prog = gl.createProgram();
  for (const [t, s] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
    const sh = gl.createShader(t); gl.shaderSource(sh, s); gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS) && !gl.isContextLost()) console.error(gl.getShaderInfoLog(sh));
    gl.attachShader(prog, sh);
  }
  gl.linkProgram(prog); gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, "p"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const U = (n) => gl.getUniformLocation(prog, n);
  const u = Object.fromEntries(["photo", "around", "ext", "look", "sweep", "lo", "hi", "lod", "near", "cyl", "vert", "wrap"].map((n) => [n, U(n)]));
  const wrap = geo.sweep > 2 * Math.PI - 0.02;
  gl.uniform1i(u.photo, 0); gl.uniform1i(u.around, 1); gl.uniform1i(u.near, 2);
  gl.uniform1f(u.sweep, geo.sweep); gl.uniform1f(u.lo, geo.lo); gl.uniform1f(u.hi, geo.hi);
  gl.uniform1i(u.cyl, geo.cyl); gl.uniform1i(u.vert, geo.vert); gl.uniform1i(u.wrap, wrap);
  const texture = (unit, wrapS) => {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapS); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  };
  texture(0, wrap ? gl.REPEAT : gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
  for (const n of [1, 2]) { texture(n, gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); }

  function upload(im) {
    // misure massime della scheda grafica e un tetto alla memoria (32 megapixel; 12 sui telefoni)
    const max = gl.getParameter(gl.MAX_TEXTURE_SIZE), budget = (matchMedia("(pointer: coarse)").matches ? 12 : 32) * 1e6;
    const w = im.naturalWidth, h = im.naturalHeight, k = Math.min(1, max / Math.max(w, h), Math.sqrt(budget / (w * h)));
    let src = im;
    if (k < 1) {
      src = Object.assign(document.createElement("canvas"), { width: Math.floor(w * k), height: Math.floor(h * k) });
      const cx = src.getContext("2d", { colorSpace }); cx.imageSmoothingQuality = "high"; cx.drawImage(im, 0, 0, src.width, src.height);
    }
    if (!ready) {
      for (const [unit, R] of [[1, 9], [2, 2]]) {
        const s = surroundings(im, geo, colorSpace, R);
        gl.activeTexture(gl.TEXTURE0 + unit);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, s.W, s.H, 0, gl.RGBA, gl.UNSIGNED_BYTE, s.data);
      }
    }
    gl.activeTexture(gl.TEXTURE0);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src);
    gl.generateMipmap(gl.TEXTURE_2D);
    texW = Math.max(src.width, src.height);
    if (src !== im) src.width = src.height = 0;
    ready = true;
    canvas.classList.add("ready");
    draw();
  }

  // ---- vista: x, y = direzione; fov = apertura del lato corto dello schermo
  const across = [geo.lo, geo.hi], along = [-geo.sweep / 2, geo.sweep / 2];
  const view = { x: 0, y: geo.vert ? 0 : (geo.lo + geo.hi) / 2, fov: 1 };
  const size = () => ({ w: canvas.clientWidth || 1, h: canvas.clientHeight || 1 });
  const half = (fov = view.fov) => { const { w, h } = size(), t = Math.tan(fov / 2), m = Math.min(w, h); return { tx: (t * w) / m, ty: (t * h) / m }; };
  const FMIN = 12 * RAD, FMAX = 105 * RAD;
  // all'apertura: la vista più ampia che la foto riempie tutta, senza zone vuote
  function fit() {
    const { w, h } = size(), m = Math.min(w, h), [vx, vy] = geo.vert ? [geo.hi - geo.lo, geo.sweep] : [geo.sweep, geo.hi - geo.lo];
    const t = Math.min(Math.tan(Math.min(vy * 0.94, 2.4) / 2) * (m / h), Math.tan(Math.min(vx * 0.94, 2.4) / 2) * (m / w));
    return clamp(2 * Math.atan(t), FMIN, 80 * RAD);
  }
  // si può guardare un po' oltre il bordo (lì c'è lo sfumato), mai perdersi lontano dalla foto
  function limit() {
    view.fov = clamp(view.fov, FMIN, FMAX);
    const { tx, ty } = half(), hx = Math.atan(tx), hy = Math.atan(ty);
    const keep = (v, [a, b], r) => { const lo = a + r * 0.6, hi = b - r * 0.6; return lo > hi ? (a + b) / 2 : clamp(v, lo, hi); };
    const [rx, ry] = geo.vert ? [across, along] : [along, across];
    if (wrap && !geo.vert) view.x = Math.atan2(Math.sin(view.x), Math.cos(view.x)); else view.x = keep(view.x, rx, hx);
    view.y = clamp(keep(view.y, ry, hy), -Math.PI / 2, Math.PI / 2);
  }
  function draw() {
    if (raf || dead) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      if (dead || !ready) return;
      const { w, h } = size(), dpr = Math.min(devicePixelRatio || 1, 2), W = Math.round(w * dpr), H = Math.round(h * dpr);
      if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
      gl.viewport(0, 0, W, H);
      const { tx, ty } = half();
      gl.uniform2f(u.ext, tx, ty); gl.uniform2f(u.look, view.x, view.y);
      gl.uniform1f(u.lod, Math.max(0, Math.log2(((texW / geo.sweep) * 2 * tx) / W))); // pixel della foto per pixel dello schermo
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    });
  }

  // ---- gesti: trascina (con inerzia), rotella o due dita per lo zoom, doppio clic, frecce, + e -
  let anim = 0;
  const stop = () => { cancelAnimationFrame(anim); anim = 0; };
  const perPx = () => (2 * Math.tan(view.fov / 2)) / Math.min(size().w, size().h);
  const move = (dx, dy) => { const k = perPx(); view.x -= (dx * k) / Math.max(Math.cos(view.y), 0.3); view.y += dy * k; limit(); draw(); };
  const glide = (vx, vy) => {
    stop();
    let last = performance.now();
    const run = (t) => {
      const dt = Math.min(40, t - last); last = t;
      move(vx * dt, vy * dt);
      const f = Math.exp(-dt / 260); vx *= f; vy *= f;
      anim = Math.hypot(vx, vy) > 0.02 && !dead ? requestAnimationFrame(run) : 0;
    };
    anim = requestAnimationFrame(run);
  };
  const zoomTo = (to) => {
    stop();
    const from = view.fov, t0 = performance.now();
    const run = (t) => {
      const k = clamp((t - t0) / 260, 0, 1); view.fov = from + (to - from) * (1 - (1 - k) ** 3); limit(); draw();
      anim = k < 1 && !dead ? requestAnimationFrame(run) : 0;
    };
    anim = requestAnimationFrame(run);
  };
  const fingers = new Map();
  let trail = [], gap = 0;
  const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a.x - b.x, a.y - b.y) || 1; };
  canvas.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse" && e.button) return;
    e.stopPropagation(); e.preventDefault(); stop();
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    try { canvas.setPointerCapture(e.pointerId); } catch { /* evento simulato */ }
    trail = []; if (fingers.size === 2) gap = spread();
    canvas.classList.add("grab");
  });
  canvas.addEventListener("pointermove", (e) => {
    const p = fingers.get(e.pointerId);
    if (!p) return;
    const dx = e.clientX - p.x, dy = e.clientY - p.y, n = fingers.size;
    p.x = e.clientX; p.y = e.clientY;
    if (n === 2) { const g = spread(); view.fov = clamp((view.fov * gap) / g, FMIN, FMAX); gap = g; trail = []; }
    else { trail.push([performance.now(), dx, dy]); if (trail.length > 6) trail.shift(); }
    move(dx / n, dy / n);
  });
  const up = (e) => {
    if (!fingers.delete(e.pointerId) || fingers.size) { trail = []; return; }
    canvas.classList.remove("grab");
    const now = performance.now(), r = trail.filter((s) => now - s[0] < 90);
    if (r.length > 1 && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      const dt = Math.max(16, now - r[0][0]); glide(r.reduce((s, x) => s + x[1], 0) / dt, r.reduce((s, x) => s + x[2], 0) / dt);
    }
  };
  canvas.addEventListener("pointerup", up);
  canvas.addEventListener("pointercancel", up);
  canvas.addEventListener("lostpointercapture", up);
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault(); e.stopPropagation(); stop();
    // due dita di lato sul trackpad = girarsi; su e giù (o pizzico) = zoom, come nelle foto
    if (!e.ctrlKey && Math.abs(e.deltaX) > Math.abs(e.deltaY)) return move(-e.deltaX, 0);
    view.fov *= Math.exp(e.deltaY * (e.ctrlKey ? 0.012 : 0.0022)); limit(); draw();
  }, { passive: false });
  canvas.addEventListener("dblclick", (e) => { e.stopPropagation(); const f = fit(); zoomTo(view.fov < f * 0.8 ? f : f * 0.45); });
  const onKey = (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.target.matches?.("input, textarea, select")) return;
    const step = Math.min(size().w, size().h) * 0.12;
    const m = { ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[e.key];
    if (m) glide(m[0] / 260, m[1] / 260);
    else if (e.key === "+" || e.key === "=") zoomTo(Math.max(FMIN, view.fov * 0.75));
    else if (e.key === "-") zoomTo(Math.min(FMAX, view.fov / 0.75));
    else return;
    e.preventDefault();
  };
  document.addEventListener("keydown", onKey);
  let touched = false;
  const ro = new ResizeObserver(() => { if (!touched) view.fov = fit(); limit(); draw(); });
  for (const n of ["pointerdown", "wheel"]) canvas.addEventListener(n, () => (touched = true), { passive: true });
  ro.observe(canvas);
  view.fov = fit(); limit();
  canvas.addEventListener("webglcontextlost", () => fail(new Error(tr("memoria grafica esaurita"))));

  (async () => {
    let shown = false, err;
    for (const url of sources) {
      try {
        const im = await loadImage(url);
        if (dead) return;
        upload(im); shown = true;
      } catch (e) { err = e; }
    }
    if (!shown) fail(err);
  })();

  return {
    view, // letto dalle prove
    destroy() {
      dead = true; stop(); cancelAnimationFrame(raf); ro.disconnect();
      document.removeEventListener("keydown", onKey);
      gl.getExtension("WEBGL_lose_context")?.loseContext(); // libera subito la memoria grafica
      canvas.remove();
    },
  };
}
