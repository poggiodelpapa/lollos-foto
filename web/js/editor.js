// Editor: ritaglio, rotazione, luce e colore. Lavora su una copia in memoria e salva un file
// nuovo nella cartella Download: l'originale sul disco non viene mai toccato.
import { $, h, icon, toast, tr } from "./core.js";

const ASPECTS = [[tr("Libero"), 0], [tr("Originale"), -1], ["1:1", 1], ["4:3", 4 / 3], ["3:2", 3 / 2], ["16:9", 16 / 9], ["3:4", 3 / 4], ["9:16", 9 / 16]];
const SLIDERS = [["b", tr("Luminosità")], ["c", tr("Contrasto")], ["s", tr("Saturazione")]];

export function openEditor({ id, name, src, note }) {
  const st = { rot: 0, flip: false, crop: { x: 0, y: 0, w: 1, h: 1 }, b: 1, c: 1, s: 1, aspect: 0 };
  const img = new Image();
  const canvas = h("canvas", { class: "ed-canvas" });
  const cropEl = h("div", { class: "ed-crop" }, ["nw", "ne", "sw", "se"].map((k) => h("i", { class: "ed-handle " + k, dataset: { k } })));
  const frame = h("div", { class: "ed-frame" }, canvas, cropEl);
  const stage = h("div", { class: "ed-stage" }, h("div", { class: "loading-bar" }));
  const sliders = {};
  const aspectRow = h("div", { class: "chip-row" }, ASPECTS.map(([label, v]) => h("button", { class: "chip" + (v === 0 ? " on" : ""), dataset: { v } }, label)));
  const panel = h("aside", { class: "ed-panel" },
    h("h3", {}, tr("Ruota")),
    h("div", { class: "row" },
      h("button", { class: "btn", onclick: () => rotate(-90) }, tr("↺ Sinistra")),
      h("button", { class: "btn", onclick: () => rotate(90) }, tr("↻ Destra")),
      h("button", { class: "btn", onclick: () => { st.flip = !st.flip; st.crop.x = 1 - st.crop.x - st.crop.w; draw(); } }, tr("Specchia"))),
    h("h3", {}, tr("Ritaglia")), aspectRow,
    h("h3", {}, tr("Luce e colore")),
    SLIDERS.map(([k, label]) => {
      const input = h("input", { type: "range", min: "0.5", max: "1.5", step: "0.01", value: "1", "aria-label": label });
      const out = h("output", {}, "0");
      input.addEventListener("input", () => { st[k] = +input.value; out.textContent = String(Math.round((st[k] - 1) * 100)); paintFilter(); });
      sliders[k] = [input, out];
      return h("label", { class: "ed-slider" }, h("span", {}, label), input, out);
    }),
    h("button", { class: "btn ghost", onclick: reset }, tr("Ripristina tutto")),
    h("p", { class: "muted small" }, note || "", " " + tr("Il risultato viene salvato come nuovo file JPEG nella cartella Download; l'originale resta intatto.")));
  const saveBtn = h("button", { class: "btn primary", disabled: true, onclick: save }, tr("Salva una copia"));
  const root = h("div", { class: "editor" },
    h("header", { class: "ed-top" },
      h("button", { class: "btn", onclick: close }, tr("Annulla")),
      h("b", { html: `${icon("settings", 18)} ${tr("Modifica")}` }), saveBtn),
    h("div", { class: "ed-body" }, stage, panel));
  $("#dialog-root").append(root);

  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  document.addEventListener("keydown", onKey, true);
  const ro = new ResizeObserver(() => img.naturalWidth && draw());
  ro.observe(stage);
  function close() { ro.disconnect(); document.removeEventListener("keydown", onKey, true); root.remove(); }

  img.onload = () => { stage.innerHTML = ""; stage.append(frame); saveBtn.disabled = false; draw(); };
  img.onerror = () => { close(); toast(tr("Impossibile aprire l'immagine nell'editor")); };
  img.src = src;

  // dimensioni dell'immagine dopo la rotazione
  const rdim = () => (st.rot % 180 ? [img.naturalHeight, img.naturalWidth] : [img.naturalWidth, img.naturalHeight]);

  function paint(ctx, scale) {
    const [RW, RH] = rdim();
    ctx.save();
    ctx.scale(scale, scale);
    ctx.translate(RW / 2, RH / 2);
    ctx.scale(st.flip ? -1 : 1, 1); // lo specchio agisce su ciò che si vede, dopo la rotazione
    ctx.rotate((st.rot * Math.PI) / 180);
    ctx.drawImage(img, -img.naturalWidth / 2, -img.naturalHeight / 2);
    ctx.restore();
  }

  function draw() {
    const [RW, RH] = rdim();
    const scale = Math.min((stage.clientWidth - 48) / RW, (stage.clientHeight - 48) / RH, 1);
    const w = Math.max(1, Math.round(RW * scale)), hh = Math.max(1, Math.round(RH * scale));
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(hh * dpr);
    canvas.style.width = frame.style.width = w + "px";
    canvas.style.height = frame.style.height = hh + "px";
    paint(canvas.getContext("2d"), (w * dpr) / RW);
    paintFilter();
    paintCrop();
  }

  const paintFilter = () => (canvas.style.filter = `brightness(${st.b}) contrast(${st.c}) saturate(${st.s})`);

  function paintCrop() {
    const c = st.crop;
    Object.assign(cropEl.style, { left: c.x * 100 + "%", top: c.y * 100 + "%", width: c.w * 100 + "%", height: c.h * 100 + "%" });
  }

  function rotate(deg) {
    const c = st.crop, cw = deg > 0;
    // il riquadro di ritaglio ruota insieme all'immagine
    st.crop = cw ? { x: 1 - c.y - c.h, y: c.x, w: c.h, h: c.w } : { x: c.y, y: 1 - c.x - c.w, w: c.h, h: c.w };
    st.rot = (st.rot + (st.flip ? -deg : deg) + 360) % 360; // specchiata, la rotazione va al contrario
    if (st.aspect) st.aspect = 1 / st.aspect;
    draw();
  }

  function setAspect(v) {
    const [RW, RH] = rdim();
    st.aspect = v === -1 ? RW / RH : v;
    if (!st.aspect) return;
    let w = 1, hh = RW / st.aspect / RH; // in frazioni dell'immagine ruotata
    if (hh > 1) { hh = 1; w = (RH * st.aspect) / RW; }
    st.crop = { x: (1 - w) / 2, y: (1 - hh) / 2, w, h: hh };
    paintCrop();
  }
  aspectRow.addEventListener("click", (e) => {
    const b = e.target.closest(".chip");
    if (!b) return;
    for (const x of aspectRow.children) x.classList.toggle("on", x === b);
    setAspect(+b.dataset.v);
  });

  function reset() {
    Object.assign(st, { rot: 0, flip: false, crop: { x: 0, y: 0, w: 1, h: 1 }, b: 1, c: 1, s: 1, aspect: 0 });
    for (const [input, out] of Object.values(sliders)) { input.value = "1"; out.textContent = "0"; }
    for (const x of aspectRow.children) x.classList.toggle("on", x.dataset.v === "0");
    draw();
  }

  // trascinamento del riquadro e delle maniglie
  let drag = null;
  cropEl.addEventListener("pointerdown", (e) => {
    const r = frame.getBoundingClientRect();
    drag = { k: e.target.dataset.k || "move", sx: e.clientX, sy: e.clientY, w: r.width, h: r.height, c: { ...st.crop } };
    cropEl.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  cropEl.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = (e.clientX - drag.sx) / drag.w, dy = (e.clientY - drag.sy) / drag.h, o = drag.c, MIN = 0.06;
    let { x, y, w, h: hh } = o;
    if (drag.k === "move") { x = clamp(o.x + dx, 0, 1 - o.w); y = clamp(o.y + dy, 0, 1 - o.h); }
    else {
      const left = drag.k.includes("w"), top = drag.k.includes("n");
      let x2 = o.x + o.w, y2 = o.y + o.h;
      if (left) x = clamp(o.x + dx, 0, x2 - MIN); else x2 = clamp(x2 + dx, o.x + MIN, 1);
      if (top) y = clamp(o.y + dy, 0, y2 - MIN); else y2 = clamp(y2 + dy, o.y + MIN, 1);
      w = x2 - x; hh = y2 - y;
      if (st.aspect) {
        // mantiene la proporzione: l'altezza segue la larghezza, restando dentro l'immagine
        const [RW, RH] = rdim(), k = RW / st.aspect / RH;
        hh = w * k;
        const room = top ? y2 : 1 - y;
        if (hh > room) { hh = room; w = hh / k; if (left) x = x2 - w; }
        if (top) y = y2 - hh;
      }
    }
    st.crop = { x, y, w, h: hh };
    paintCrop();
  });
  cropEl.addEventListener("pointerup", () => (drag = null));

  async function save() {
    saveBtn.disabled = true;
    saveBtn.textContent = tr("Preparo il file…");
    await new Promise((r) => setTimeout(r, 30));
    try {
      const [RW, RH] = rdim(), c = st.crop;
      const cx = Math.round(c.x * RW), cy = Math.round(c.y * RH);
      const cw = Math.max(1, Math.round(c.w * RW)), ch = Math.max(1, Math.round(c.h * RH));
      const out = document.createElement("canvas");
      out.width = cw; out.height = ch;
      const ctx = out.getContext("2d");
      ctx.translate(-cx, -cy);
      paint(ctx, 1);
      if (st.b !== 1 || st.c !== 1 || st.s !== 1) adjust(ctx, cw, ch, st);
      const blob = await new Promise((r) => out.toBlob(r, "image/jpeg", 0.93));
      if (!blob) throw new Error(tr("immagine troppo grande per il browser"));
      const a = h("a", { href: URL.createObjectURL(blob), download: name.replace(/\.[^.]+$/, "") + tr("_modificata") + ".jpg" });
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 10000);
      toast(tr("Copia salvata in Download ({w} × {h}). L'originale non è stato toccato.", { w: cw, h: ch }), 5000);
      close();
    } catch (e) {
      toast(tr("Salvataggio non riuscito: {error}", { error: e.message }), 6000);
      saveBtn.disabled = false; saveBtn.textContent = tr("Salva una copia");
    }
  }
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// Stesse formule dei filtri CSS (brightness, contrast, saturate, in quest'ordine), applicate ai pixel:
// così il file salvato è identico all'anteprima anche nei browser senza filtri sul canvas.
function adjust(ctx, w, hh, { b, c, s }) {
  const STRIP = 512;
  for (let y = 0; y < hh; y += STRIP) {
    const d = ctx.getImageData(0, y, w, Math.min(STRIP, hh - y)), p = d.data;
    for (let i = 0; i < p.length; i += 4) {
      let r = p[i] * b, g = p[i + 1] * b, bl = p[i + 2] * b;
      r = (r - 127.5) * c + 127.5; g = (g - 127.5) * c + 127.5; bl = (bl - 127.5) * c + 127.5;
      r = clamp(r, 0, 255); g = clamp(g, 0, 255); bl = clamp(bl, 0, 255);
      const l = 0.2126 * r + 0.7152 * g + 0.0722 * bl;
      p[i] = l + (r - l) * s; p[i + 1] = l + (g - l) * s; p[i + 2] = l + (bl - l) * s;
    }
    ctx.putImageData(d, 0, y);
  }
}
