// Visualizzatore a schermo intero: zoom, video, Motion Photo, presentazione, pannello info.
import { L, $, h, api, fmt, icon, toast, dialog, esc, subtypeIs, dayHash as dayHashOf, locale, tr } from "./core.js";
import { openEditor } from "./editor.js";
import { geometry, openPano } from "./pano.js";
import { openPlayer } from "./player.js";

const root = $("#viewer");
let S = null; // stato corrente
let player = null; // video aperto (o Motion Photo in riproduzione)

let closing = null;

export function openViewer(items, pos, { onChange, locate } = {}) {
  if (closing) { clearTimeout(closing); closing = null; root.classList.remove("closing", "fly"); }
  root.style.backgroundColor = "";
  if (!S) history.pushState({ viewer: true }, "");
  let info = false;
  try { info = localStorage.getItem("lollos-info") === "1"; } catch {}
  S = { items, pos, onChange, locate, scale: 1, tx: 0, ty: 0, info, detail: null, override: null, slide: null, token: 0 };
  build();
  if (S.info) {
    const el = $(".v-info", root);
    el.classList.add("opening");
    setTimeout(() => el.classList.remove("opening"), 450);
    renderInfo();
  }
  show(pos);
  wake();
}

export function closeViewer(viaHistory = false, fly = true) {
  if (!S) return;
  stopSlideshow();
  closePano();
  endFaceDraw();
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  const cb = S.onChange;
  cb?.(); // prima aggiorno la griglia (es. il cuore dei preferiti), così la miniatura di arrivo è quella definitiva
  const flew = fly && flyBack(); // non quando si va a un'altra pagina: la miniatura non sarebbe più lì
  stopGlide();
  S = null;
  miniMap?.remove(); miniMap = null;
  clearTimeout(idleTimer);
  player?.video.pause();
  // la foto torna nella sua miniatura (flyBack) e il resto svanisce; senza miniatura visibile: dissolvenza
  root.classList.add("closing");
  root.classList.toggle("fly", flew);
  closing = setTimeout(() => {
    closing = null;
    closePlayer();
    root.classList.remove("closing", "fly");
    root.style.backgroundColor = "";
    root.hidden = true;
    root.innerHTML = "";
  }, 240);
  document.body.classList.remove("viewer-open");
  if (!viaHistory && history.state?.viewer) history.back();
}

// Rettangolo in cui si vede davvero la foto (adattata allo schermo, con zoom e spostamento correnti)
function shownRect(img) {
  const box = $(".v-media", root).getBoundingClientRect();
  const nw = img.naturalWidth, nh = img.naturalHeight;
  const fit = Math.min(box.width / nw, box.height / nh);
  const w = nw * fit * S.scale, hh = nh * fit * S.scale;
  const cx = box.left + box.width / 2 + S.tx, cy = box.top + box.height / 2 + S.ty;
  return { left: cx - w / 2, top: cy - hh / 2, width: w, height: hh };
}

// La foto aperta "vola" fino alla sua miniatura nell'elenco da cui l'hai aperta (portandola in vista se serve)
function flyBack() {
  const img = $(".v-img", root);
  if (!img || !img.naturalWidth || matchMedia("(prefers-reduced-motion: reduce)").matches) return false;
  const i = cur();
  let tile = null;
  try { tile = S.locate?.(i) || null; } catch {}
  tile = tile || [...document.querySelectorAll(`.tile[data-id="${L.id[i]}"]`)].find((el) => el.offsetParent);
  if (!tile) return false;
  const to = tile.getBoundingClientRect();
  if (!to.width || to.bottom < 0 || to.top > innerHeight || to.right < 0 || to.left > innerWidth) return false;
  const from = shownRect(img);
  const fly = img.cloneNode();
  fly.removeAttribute("style");
  fly.className = "v-fly";
  Object.assign(fly.style, { left: from.left + "px", top: from.top + "px", width: from.width + "px", height: from.height + "px" });
  document.body.append(fly);
  tile.classList.add("landing"); // la miniatura vera resta nascosta finché la foto non è arrivata
  const px = (r) => ({ left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px" });
  const anim = fly.animate([{ ...px(from), borderRadius: "0px" }, { ...px(to), borderRadius: "3px" }],
    { duration: 320, easing: "cubic-bezier(.2, .75, .25, 1)", fill: "forwards" });
  const done = () => { fly.remove(); tile.classList.remove("landing"); };
  anim.finished.then(done, done);
  setTimeout(done, 700); // se il browser sospende l'animazione, la miniatura ricompare comunque
  return true;
}

export const viewerOpen = () => !!S;
window.addEventListener("popstate", () => { if (S) closeViewer(true); });

// stessa pagina già aperta (es. "vai alla data" due volte): il cambio di hash non scatterebbe, lo forzo
function setHash(hash) {
  if (location.hash === hash) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = hash;
}

function go(hash) {
  // chiudere il visualizzatore fa un passo indietro nella cronologia: la nuova pagina va aperta dopo,
  // altrimenti quel passo indietro la annulla (era il "torna indietro" cliccando la mappa)
  if (history.state?.viewer) {
    let done = false;
    const open = () => { if (!done) { done = true; setHash(hash); } };
    window.addEventListener("popstate", () => setTimeout(open, 0), { once: true });
    setTimeout(open, 400);
    closeViewer(false, false);
  } else { closeViewer(false, false); setHash(hash); }
}

// Dove sta questa foto nella libreria: il suo giorno nella timeline (o nella sua cartella, se è fuori dalla home)
function dateHash() { return dayHashOf(cur()); }

// ---------------------------------------------------------------- comandi che compaiono solo quando servono
// Barra in alto, frecce, striscia di miniature e comandi dei video stanno sopra la foto (che resta a tutto schermo): compaiono
// quando muovi il mouse, cambi foto o tocchi lo schermo, e svaniscono dopo un secondo di quiete.
// Restano visibili finché il puntatore è sopra di loro.
let idleTimer = null;
const overUi = () => $(".v-top:hover, .v-nav:hover, .v-strip:hover, .v-bar:hover, .v-bar:active", root);
let touching = false, lastTouch = 0, glideRaf = 0;
const ZMAX = 10;
function wake(ms = 1000) {
  if (!S) return;
  root.classList.remove("idle");
  clearTimeout(idleTimer);
  idleTimer = setTimeout(function rest() {
    if (!S) return;
    if (overUi()) { idleTimer = setTimeout(rest, 800); return; }
    root.classList.add("idle");
  }, ms);
}

function build() {
  root.hidden = false;
  document.body.classList.add("viewer-open");
  root.innerHTML = `
    <div class="v-stage">
      <div class="v-media"></div>
      <button class="v-nav prev" aria-label="${tr("Precedente")}">${icon("left", 28)}</button>
      <button class="v-nav next" aria-label="${tr("Successiva")}">${icon("right", 28)}</button>
      <div class="v-top">
        <button class="v-btn" data-a="close" title="${tr("Chiudi (Esc)")}">${icon("back", 22)}</button>
        <button class="v-title" data-a="date" title="${tr("Vai a questo giorno nella timeline")}"></button>
        <span class="v-count"></span>
        <div class="v-versions" role="group" aria-label="${tr("Versioni dello stesso scatto")}" hidden></div>
        <span class="v-spacer"></span>
        <button class="v-btn wide" data-a="pano" title="${tr("Guardati intorno: trascina, rotella per lo zoom (P)")}" hidden>${icon("pano", 18)} ${tr("Panorama")}</button>
        <button class="v-btn wide" data-a="motion" title="${tr("Riproduci Motion Photo")}" hidden>${icon("play", 16)} Motion</button>
        <button class="v-btn" data-a="slide" title="${tr("Presentazione (Spazio)")}">${icon("play", 20)}</button>
        <button class="v-btn" data-a="edit" title="${tr("Modifica (salva una copia)")}">${icon("settings", 20)}</button>
        <button class="v-btn" data-a="fav" title="${tr("Preferito (F)")}">${icon("heart", 20)}</button>
        <button class="v-btn" data-a="reveal" title="${tr("Mostra nel Finder")}">${icon("folder", 20)}</button>
        <button class="v-btn" data-a="info" title="${tr("Informazioni (I)")}">${icon("info", 20)}</button>
      </div>
      <div class="v-note" hidden></div>
      <div class="v-strip" hidden><div class="v-strip-track"></div></div>
    </div>
    <aside class="v-info" ${S.info ? "" : "hidden"}></aside>`;
  const stage = $(".v-stage", root);
  root.onclick = (e) => {
    const a = e.target.closest("[data-a]")?.dataset.a;
    if (a === "close") closeViewer();
    else if (a === "fav") toggleFav();
    else if (a === "info") toggleInfo();
    else if (a === "slide") S.slide ? stopSlideshow() : startSlideshow();
    else if (a === "motion") toggleMotion();
    else if (a === "pano") togglePano();
    else if (a === "edit") edit();
    else if (a === "reveal") reveal();
    else if (a === "date") go(dateHash());
    else if (e.target.closest(".v-versions [data-variant]")) { const v = e.target.closest("[data-variant]"); switchVersion(+v.dataset.variant, v.dataset.kind); }
    else if (e.target.closest("[data-strip]")) { const p = +e.target.closest("[data-strip]").dataset.strip; if (p !== S.pos) show(p); }
    else if (e.target.closest(".v-nav.prev")) step(-1);
    else if (e.target.closest(".v-nav.next")) step(1);
  };
  stage.addEventListener("wheel", onWheel, { passive: false });
  root.classList.remove("idle");
  stage.addEventListener("mousemove", () => wake());
  stage.addEventListener("mouseleave", () => { if (!S || $(".v-bar:active", root)) return; clearTimeout(idleTimer); root.classList.add("idle"); });
  // un clic su un pulsante non gli dà la tastiera: Spazio deve restare play/pausa, non ripetere quel pulsante
  stage.addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
  // ---- gesti col mouse: doppio clic = ingrandisci/riduci (sui video: schermo intero), trascina = sposta la foto ingrandita
  let drag = null;
  stage.addEventListener("dblclick", (e) => {
    if (Date.now() - lastTouch <= 800 || !e.target.closest(".v-media")) return;
    if (!player) zoomTo(S.scale > 1 ? 1 : 2.5, e, true);
    else if (e.target === player.video) toggleFullscreen();
  });
  stage.addEventListener("pointerdown", (e) => {
    if (!S || e.pointerType !== "mouse" || S.scale <= 1 || !e.target.closest(".v-img")) return;
    stopGlide();
    drag = { x: e.clientX - S.tx, y: e.clientY - S.ty };
    try { stage.setPointerCapture(e.pointerId); } catch {}
    e.preventDefault();
  });
  stage.addEventListener("pointermove", (e) => { if (drag && S && e.pointerType === "mouse") { S.tx = e.clientX - drag.x; S.ty = e.clientY - drag.y; applyZoom(); } });
  const endMouse = (e) => { if (e.pointerType === "mouse") drag = null; };
  stage.addEventListener("pointerup", endMouse);
  stage.addEventListener("pointercancel", endMouse);

  // ---- gesti con le dita (eventi touch: sui browser dei telefoni sono i più affidabili per il pizzico)
  // due dita = zoom attorno al punto tra le dita; un dito su foto ingrandita = sposta (e continua per inerzia);
  // un dito su foto normale = la foto segue il dito e, se lo scorrimento è ampio, passa alla precedente/successiva;
  // doppio tocco = ingrandisci/riduci; tocco singolo = mostra/nasconde i comandi.
  let t = null, lastTap = null, tapTimer = null;
  const mid = (a, b) => ({ x: (a.clientX + b.clientX) / 2, y: (a.clientY + b.clientY) / 2 });
  const gap = (a, b) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) || 1;
  const startPinch = (a, b) => { const m = mid(a, b); t.mode = "pinch"; t.multi = true; t.pinch = { d: gap(a, b), scale: S.scale, mx: m.x, my: m.y, tx: S.tx, ty: S.ty }; };
  const startPan = (a) => { t.mode = S.scale > 1.001 ? "pan" : "swipe"; t.ox = a.clientX - S.tx; t.oy = a.clientY - S.ty; t.samples = [[performance.now(), a.clientX, a.clientY]]; };
  stage.addEventListener("touchstart", (e) => {
    if (!S) return;
    lastTouch = Date.now();
    if (!t && (!e.target.closest(".v-media") || e.target.closest(".v-player, button, .v-pano") || !$(".v-img", root))) return;
    e.preventDefault(); // niente zoom della pagina né clic simulati: i gesti li gestisco io
    stopGlide();
    touching = true;
    const [a, b] = e.touches;
    if (!t) t = { x: a.clientX, y: a.clientY, t0: Date.now(), multi: false };
    if (e.touches.length >= 2) startPinch(a, b);
    else startPan(a);
  }, { passive: false });
  stage.addEventListener("touchmove", (e) => {
    if (!S || !t) return;
    e.preventDefault();
    const [a, b] = e.touches;
    if (t.mode === "pinch" && b) {
      const pz = t.pinch, box = $(".v-media", root).getBoundingClientRect(), ox = box.left + box.width / 2, oy = box.top + box.height / 2;
      const raw = (pz.scale * gap(a, b)) / pz.d;
      // oltre i limiti (sotto 1×, sopra il massimo) lo zoom oppone resistenza e al rilascio rientra
      const ns = raw < 1 ? Math.max(0.55, 1 - (1 - raw) * 0.45) : raw > ZMAX ? Math.min(ZMAX * 1.3, ZMAX + (raw - ZMAX) * 0.25) : raw;
      const m = mid(a, b);
      // il punto della foto che stava tra le dita resta tra le dita, anche se le dita si spostano
      S.tx = m.x - ox - ((pz.mx - ox - pz.tx) * ns) / pz.scale;
      S.ty = m.y - oy - ((pz.my - oy - pz.ty) * ns) / pz.scale;
      S.scale = ns;
      applyZoom(true);
    } else if (t.mode === "pan") {
      const bd = bounds();
      S.tx = rubber(a.clientX - t.ox, bd.mx);
      S.ty = rubber(a.clientY - t.oy, bd.my);
      t.samples.push([performance.now(), a.clientX, a.clientY]);
      if (t.samples.length > 6) t.samples.shift();
      applyZoom(true);
    } else if (t.mode === "swipe") {
      const dx = a.clientX - t.x, dy = a.clientY - t.y;
      if (!t.locked && Math.hypot(dx, dy) > 8) t.locked = Math.abs(dx) > Math.abs(dy) ? "x" : dy > 0 ? "down" : "y";
      t.samples.push([performance.now(), a.clientX, a.clientY]);
      if (t.samples.length > 6) t.samples.shift();
      if (t.locked === "x") { S.tx = dx; S.ty = 0; applyZoom(true); }
      else if (t.locked === "down") {
        // la foto segue il dito, rimpicciolendosi un po'; lo sfondo diventa trasparente e lascia vedere l'elenco
        const k = Math.max(0, dy) / innerHeight;
        S.scale = Math.max(0.55, 1 - k * 0.7); S.tx = dx; S.ty = Math.max(0, dy);
        applyZoom(true);
        root.classList.add("dragging");
        root.style.backgroundColor = `rgba(0, 0, 0, ${Math.max(0, 1 - k * 2.2).toFixed(3)})`;
      }
    }
  }, { passive: false });
  const touchEnd = (e) => {
    if (!S || !t) { touching = false; return; }
    lastTouch = Date.now();
    if (e.touches.length === 1) { startPan(e.touches[0]); t.multi = true; return; } // resta un dito dopo il pizzico
    if (e.touches.length) return;
    touching = false;
    const g = t; t = null;
    const c = e.changedTouches[0];
    const dx = c.clientX - g.x, dy = c.clientY - g.y;
    // dito appena appoggiato e tolto: è un tocco, anche se la foto è ingrandita (serve per il doppio tocco che riduce)
    const isTap = !g.multi && Math.hypot(dx, dy) <= 10 && Date.now() - g.t0 <= 350;
    if (!isTap && (g.mode === "pan" || (g.mode === "pinch" && S.scale > 1.001))) {
      const smp = g.samples || [];
      const last = smp[smp.length - 1], first = smp.find((x) => last && last[0] - x[0] < 90) || last;
      const dt = last && first && last[0] - first[0] > 0 ? last[0] - first[0] : 0;
      if (g.mode === "pan" && dt) glide((last[1] - first[1]) / dt, (last[2] - first[2]) / dt);
      else settle();
      return;
    }
    if (!isTap && g.mode === "pinch") { settle(); return; }
    // un dito a foto normale: scorrimento ampio = foto precedente/successiva
    if (g.locked === "down") {
      root.classList.remove("dragging");
      const smp = g.samples || [], last = smp[smp.length - 1], first = smp.find((x) => last && last[0] - x[0] < 90) || last;
      const vy = last && first && last[0] > first[0] ? (last[2] - first[2]) / (last[0] - first[0]) : 0;
      // abbastanza in basso, o lanciata verso il basso: chiudo e la foto torna nella sua miniatura
      if (dy > Math.min(140, innerHeight * 0.18) || vy > 0.6) { closeViewer(); return; }
      root.style.backgroundColor = "";
      settle();
      return;
    }
    if (!isTap && g.locked === "x" && Math.abs(dx) > Math.min(90, innerWidth * 0.18)) {
      const target = S.pos + (dx < 0 ? 1 : -1);
      if (target >= 0 && target < S.items.length) { step(dx < 0 ? 1 : -1); return; }
    }
    if (!isTap) { settle(); return; }
    if (S.scale > 1.001) applyZoom(); // il tocco può aver spostato la foto di qualche pixel
    // tocco: un secondo tocco vicino entro 300 ms = doppio tocco (zoom), altrimenti mostra/nasconde i comandi
    if (lastTap && Date.now() - lastTap.t < 300 && Math.hypot(c.clientX - lastTap.x, c.clientY - lastTap.y) < 40) {
      clearTimeout(tapTimer); lastTap = null;
      zoomTo(S.scale > 1 ? 1 : 2.5, c, true);
      return;
    }
    lastTap = { x: c.clientX, y: c.clientY, t: Date.now() };
    clearTimeout(tapTimer);
    tapTimer = setTimeout(() => {
      lastTap = null;
      if (!S) return;
      if (root.classList.contains("idle")) wake(2500); else { clearTimeout(idleTimer); root.classList.add("idle"); }
    }, 300);
  };
  stage.addEventListener("touchend", touchEnd);
  stage.addEventListener("touchcancel", touchEnd);
}

document.addEventListener("keydown", (e) => {
  if (!S || e.metaKey || e.ctrlKey || e.altKey || e.target.matches?.("input, textarea, select") || $("#dialog-root").children.length) return;
  const k = e.key;
  if (S.draw && k === "Escape") { endFaceDraw(); e.stopPropagation(); return; }
  if ((k === "p" || k === "P") && isPano(cur())) { togglePano(); e.stopPropagation(); return; }
  if (S.pano) { if (k === "Escape") { closePano(); e.stopPropagation(); } return; } // le frecce muovono la visuale
  if (k === "Escape") { if (document.fullscreenElement) document.exitFullscreen(); else if (player?.loop) toggleMotion(); else closeViewer(); }
  else if (player && e.shiftKey && (k === "ArrowLeft" || k === "ArrowRight")) { player.skip(k === "ArrowLeft" ? -5 : 5); wake(); }
  else if (k === "ArrowLeft") { step(-1); wake(); }
  else if (k === "ArrowRight") { step(1); wake(); }
  else if (k === "f" || k === "F") toggleFav();
  else if (k === "i" || k === "I") toggleInfo();
  else if (player && (k === "m" || k === "M")) { player.mute(); wake(); }
  else if (k === " ") {
    if (e.target.closest?.("button")) return; // pulsante scelto con Tab: Spazio preme quello
    e.preventDefault();
    if (S.slide) stopSlideshow(); else if (player) { player.toggle(); wake(); } else startSlideshow();
  }
  else return;
  e.stopPropagation();
});

function step(d) {
  const n = S.pos + d;
  if (n < 0 || n >= S.items.length) { if (S.slide) stopSlideshow(); return; }
  show(n);
}

function cur() { return S.items[S.pos]; }

function show(pos) {
  closePano();
  endFaceDraw();
  S.pos = pos; S.scale = 1; S.tx = S.ty = 0; S.override = null; S.detail = null; S.full = false;
  stopGlide();
  root.classList.remove("zoomed");
  const token = ++S.token, i = cur(), id = L.id[i];
  $(".v-nav.prev", root).hidden = pos === 0;
  $(".v-nav.next", root).hidden = pos === S.items.length - 1;
  $(".v-title", root).textContent = L.t[i] ? `${fmt.day(L.t[i])} · ${fmt.time(L.t[i])}` : "";
  $(".v-count", root).textContent = S.items.length > 1 ? fmt.of(pos + 1, S.items.length) : "";
  renderStrip();
  $('[data-a="fav"]', root).classList.toggle("on", !!L.f[i]);
  $('[data-a="fav"]', root).innerHTML = icon("heart", 20, !!L.f[i]);
  $('[data-a="motion"]', root).hidden = !L.m[i];
  $('[data-a="edit"]', root).hidden = L.k[i] === 1;
  $('[data-a="pano"]', root).hidden = !isPano(i);
  $(".v-note", root).hidden = true;
  $(".v-versions", root).hidden = true;
  renderMedia(id, L.k[i] === 1, L.th[i]);
  // mentre arrivano i dati della nuova foto il pannello mostra ancora quelli vecchi: li attenuo
  $(".v-info", root).classList.add("stale");
  S.loading = api.get(`/api/asset/${id}`);
  S.loading.then((d) => {
    if (!S || token !== S.token) return;
    S.detail = d;
    if (S.scale > 1.05) sharpen(); // ingrandita prima che arrivassero i dati
    renderVersions();
    if (!d.available && !player) missingNote(d, token); // per un video decide playVideo: la copia sul Mac può bastare
    if (S.info) renderInfo();
  }).catch((e) => {
    if (!S || token !== S.token) return;
    $(".v-info", root).classList.remove("stale");
    if (S.info) $(".v-info", root).innerHTML = `<div class="i-head"><h2>${tr("Informazioni")}</h2><button class="v-btn dark" data-a="info" aria-label="${tr("Chiudi")}">${icon("x", 20)}</button></div><p class="muted">${tr("Dati non disponibili ({error}).", { error: esc(e.message) })}</p>`;
  });
  // precarica la prossima
  const nx = S.items[pos + 1];
  if (nx !== undefined && L.k[nx] !== 1) new Image().src = `/api/preview/${L.id[nx]}`;
}

async function reveal() {
  try { await api.post(`/api/reveal/${S.override ?? L.id[cur()]}`); }
  catch (e) { toast(e.message || tr("Impossibile aprire il Finder")); }
}

function note(text) { const n = $(".v-note", root); n.textContent = text; n.hidden = false; }

// Originale non raggiungibile: disco staccato, oppure file cancellato/spostato a mano mentre il disco è collegato
async function missingNote(d, token) {
  let online = d.online;
  if (online === undefined) { try { online = (await api.get("/api/status")).online; } catch { online = false; } }
  if (!S || token !== S.token) return;
  d.online = online;
  note(online
    ? tr("Questo file non c'è più sul disco: è stato cancellato o spostato. Lo tolgo dalla libreria; qui vedi l'anteprima rimasta sul Mac.")
    : d.kind === "video" ? tr("Hard disk scollegato: questo è solo un fotogramma. Il video si vede collegando il disco.")
    : tr("Hard disk scollegato: vedo solo l'anteprima salvata sul Mac."));
}

// ---------------------------------------------------------------- striscia di miniature
// Le foto vicine nell'elenco che si sta scorrendo: dove porta la freccia e dove si è, senza tornare alla griglia.
const STRIP_WIN = 40;
function renderStrip() {
  const strip = $(".v-strip", root), n = S.items.length;
  root.classList.toggle("has-strip", n > 1);
  strip.hidden = n < 2;
  if (n < 2) return;
  const track = $(".v-strip-track", strip);
  let jump = false;
  // ricostruisco solo quando la foto si avvicina a un bordo della finestra che non è anche l'inizio/fine dell'elenco
  if (S.stripFrom == null || S.pos < S.stripFrom || S.pos > S.stripTo
      || (S.pos < S.stripFrom + 6 && S.stripFrom > 0) || (S.pos > S.stripTo - 6 && S.stripTo < n - 1)) {
    S.stripFrom = Math.max(0, S.pos - STRIP_WIN);
    S.stripTo = Math.min(n - 1, S.pos + STRIP_WIN);
    let html = '<i class="v-pad"></i>';
    for (let p = S.stripFrom; p <= S.stripTo; p++) {
      const i = S.items[p], r = Math.min(1.6, Math.max(0.62, L.w[i] / L.h[i] || 1.33));
      html += `<button class="v-thumb" data-strip="${p}" style="aspect-ratio:${r.toFixed(3)}" aria-label="${tr("Foto {n}", { n: p + 1 })}">` +
        (L.th[i] ? `<img src="/api/thumb/${L.id[i]}" alt="" loading="lazy" draggable="false">` : "") +
        (L.k[i] === 1 ? `<span class="v-thumb-play">${icon("play", 9, true)}</span>` : "") + `</button>`;
    }
    track.innerHTML = html + '<i class="v-pad"></i>';
    jump = true;
  }
  let cur = null;
  for (const b of track.querySelectorAll(".v-thumb")) { const on = +b.dataset.strip === S.pos; b.classList.toggle("on", on); if (on) cur = b; }
  if (cur) centerStrip(!jump);
  // la striscia cambia larghezza (pannello info che si apre/chiude, finestra ridimensionata): ricentro subito
  if (!track._ro) { track._ro = new ResizeObserver(() => S && centerStrip(false)); track._ro.observe(track); }
}

// Porta al centro la miniatura della foto aperta. La posizione si misura rispetto alla striscia stessa
// (non con offsetLeft, che conta dal riquadro esterno e sbagliava quando la striscia è più stretta dello schermo).
function centerStrip(smooth) {
  const track = $(".v-strip-track", root), cur = track && $(".v-thumb.on", track);
  if (!cur) return;
  const t = track.getBoundingClientRect(), c = cur.getBoundingClientRect();
  const left = track.scrollLeft + (c.left + c.width / 2) - (t.left + t.width / 2);
  smooth = smooth && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  track.scrollTo({ left, behavior: smooth ? "smooth" : "auto" });
  // lo scorrimento morbido può restare a metà (interrotto o rallentato dal browser): a fine corsa ricontrollo
  clearTimeout(centerStrip.check);
  if (smooth) centerStrip.check = setTimeout(() => S && centerStrip(false), 450);
}

// la versione dello scatto mostrata ora: la principale, oppure quella scelta con il selettore delle versioni
function active() {
  const d = S.detail;
  if (!d || S.override == null) return d;
  const v = d.stack.find((x) => x.id === S.override);
  return v ? { ...d, ...v } : d;
}

// Selettore delle versioni in alto, sopra la foto: "Originale · Modificata · RAW"
function renderVersions() {
  const box = $(".v-versions", root), d = S.detail;
  if (!d || d.stack.length < 2) { box.hidden = true; return; }
  const on = S.override ?? d.id;
  box.innerHTML = "";
  box.append(...d.stack.map((v) => h("button", {
    class: v.id === on ? "on" : "", dataset: { variant: v.id, kind: v.kind },
    title: `${v.name} · ${fmt.bytes(v.size)}${v.width ? ` · ${v.width} × ${v.height}` : ""}`,
  }, v.label || v.name)));
  box.hidden = false;
}

function switchVersion(id, kind) {
  const d = S.detail;
  if (!d) return;
  endFaceDraw();
  S.override = id === d.id ? null : id;
  S.full = false; S.token++;
  S.scale = 1; S.tx = S.ty = 0;
  root.classList.remove("zoomed");
  renderMedia(id, kind === "video", false);
  renderVersions();
  if (S.info) renderInfo();
}

function renderMedia(id, isVideo, hasThumb) {
  closePlayer();
  $(".v-media", root).innerHTML = "";
  if (isVideo) playVideo(id, hasThumb); else showImage(id, hasThumb);
}

function showImage(id, hasThumb) {
  const token = S.token, img = h("img", { class: "v-img loading", alt: "", draggable: "false", src: hasThumb ? `/api/thumb/${id}` : null });
  $(".v-media", root).append(img);
  const big = new Image();
  big.onload = () => { if (S && token === S.token && !S.full) { img.src = big.src; img.classList.remove("loading"); } };
  big.onerror = () => {
    if (!S || token !== S.token) return;
    img.classList.remove("loading");
    if (!hasThumb && $(".v-note", root).hidden) note(tr("Anteprima non disponibile: collega l'hard disk."));
  };
  big.src = `/api/preview/${id}`;
}

function playVideo(id, hasThumb) {
  const token = S.token, mine = () => S && token === S.token;
  // alcuni video vanno prima adattati sul Mac (audio che il browser non legge): qualche secondo, la prima volta
  const wait = setTimeout(() => { if (mine()) note(tr("Preparo il video…")); }, 1500);
  let converted = false;
  openIn({
    src: `/api/video/${id}`, poster: hasThumb ? `/api/thumb/${id}` : null, onFullscreen: toggleFullscreen,
    onReady: () => { clearTimeout(wait); $(".v-note", root).hidden = true; },
    onEnded: () => { if (S?.slide) step(1); },
    onError: async () => {
      clearTimeout(wait);
      const d = await S?.loading.catch(() => null);
      if (!mine()) return;
      if (d?.available && !converted) {
        converted = true;
        note(tr("Converto il video in un formato leggibile (una volta sola)…"));
        player.load(`/api/playable/${id}`);
        return;
      }
      // niente da riprodurre: resta il fotogramma, da guardare e ingrandire come una foto
      closePlayer();
      if (d && !d.available) missingNote(d, token); else note(tr("Impossibile riprodurre questo video."));
      showImage(id, hasThumb);
    },
  });
}

function openIn(options) {
  closePlayer();
  player = openPlayer(options);
  $(".v-media", root).append(player.el);
}

function closePlayer() {
  player?.destroy();
  player = null;
  $('[data-a="motion"]', root)?.classList.remove("on");
}

// La Motion Photo si muove al posto della foto, senza comandi: un clic (o Esc, o di nuovo "Motion") torna alla foto
function toggleMotion() {
  if (player) return closePlayer();
  S.scale = 1; applyZoom();
  openIn({
    src: `/api/motion/${L.id[cur()]}`, loop: true, bar: false, onTap: closePlayer,
    onError: () => { closePlayer(); toast(tr("Video della Motion Photo non disponibile (serve l'hard disk)")); },
  });
  $('[data-a="motion"]', root).classList.add("on");
}

// Solo la parte con il video, non il pannello delle informazioni
function toggleFullscreen() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  else $(".v-stage", root).requestFullscreen?.().catch(() => {});
}

function loadFull() {
  // oltre un certo zoom carico l'originale della versione mostrata (solo formati che il browser sa mostrare)
  const d = active();
  if (S.full || !d || !d.available || d.kind !== "image" || !["jpg", "jpeg", "png", "webp", "gif"].includes(d.ext)) return;
  S.full = true;
  const token = S.token, full = new Image();
  full.src = `/api/original/${d.id}`;
  // lo mostro solo quando è già decodificato in memoria: niente schermo nero né riquadri che si riempiono a pezzi
  let done = false;
  const go = () => { if (!done) { done = true; swapFull(full, token); } };
  full.decode().then(go, () => {});
  // rete di sicurezza: se un browser non conclude mai la decodifica, sostituisco comunque poco dopo il caricamento
  full.onload = () => setTimeout(go, 1500);
}

function swapFull(full, token) {
  if (!S || token !== S.token) return;
  const img = $(".v-img", root);
  if (!img) return;
  // mai durante un gesto, un'animazione di zoom o lo scorrimento per inerzia: aspetto che la foto sia ferma
  if (touching || glideRaf || img.classList.contains("animating")) { setTimeout(() => swapFull(full, token), 150); return; }
  full.className = img.className;
  full.classList.remove("loading");
  full.classList.add("swapped");
  full.style.cssText = img.style.cssText;
  full._size = img._size;
  full.alt = "";
  full.draggable = false;
  img.replaceWith(full);
}

function onWheel(e) {
  const strip = e.target.closest(".v-strip");
  if (strip) { // sulla striscia la rotella scorre le miniature, non ingrandisce la foto
    e.preventDefault();
    $(".v-strip-track", strip).scrollLeft += Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
    return;
  }
  if (!$(".v-img", root) || player) return;
  e.preventDefault();
  if (S.draw) return; // mentre si disegna un riquadro la foto resta ferma
  if (!e.ctrlKey && Math.abs(e.deltaX) > Math.abs(e.deltaY) * 2 && S.scale === 1) return;
  zoomTo(S.scale * Math.exp(-e.deltaY * (e.ctrlKey ? 0.012 : 0.0022)), e);
}

function zoomTo(ns, e, animate = false) {
  stopGlide();
  const stage = $(".v-media", root).getBoundingClientRect();
  ns = Math.min(ZMAX, Math.max(1, ns));
  const cx = e.clientX - stage.left - stage.width / 2, cy = e.clientY - stage.top - stage.height / 2;
  S.tx = cx - ((cx - S.tx) * ns) / S.scale;
  S.ty = cy - ((cy - S.ty) * ns) / S.scale;
  S.scale = ns;
  if (ns === 1) S.tx = S.ty = 0;
  // doppio clic / doppio tocco: il passaggio è animato; rotella e pizzico seguono il gesto senza ritardo
  if (animate) animateZoom(); else applyZoom();
}

// Quanto si può spostare la foto ingrandita prima che ne compaia il bordo
function bounds(scale = S.scale) {
  const img = $(".v-img", root), media = $(".v-media", root);
  if (!img || !media || scale <= 1) return { mx: 0, my: 0 };
  const box = media.getBoundingClientRect();
  const nw = img.naturalWidth || box.width, nh = img.naturalHeight || box.height;
  const fit = Math.min(box.width / nw, box.height / nh);
  return { mx: Math.max(0, (nw * fit * scale - box.width) / 2), my: Math.max(0, (nh * fit * scale - box.height) / 2) };
}
const rubber = (v, m) => (v > m ? m + (v - m) * 0.35 : v < -m ? -m + (v + m) * 0.35 : v);

// free = durante un gesto: si può andare un po' oltre i limiti (resistenza elastica), al rilascio si rientra
function applyZoom(free = false) {
  const img = $(".v-img", root);
  if (!img) return;
  if (!free) {
    if (S.scale <= 1) { S.scale = 1; S.tx = S.ty = 0; }
    else { const { mx, my } = bounds(); S.tx = Math.min(mx, Math.max(-mx, S.tx)); S.ty = Math.min(my, Math.max(-my, S.ty)); }
  }
  place(img);
  img.classList.toggle("zoomed", S.scale > 1.001);
  root.classList.toggle("zoomed", S.scale > 1.001);
  sharpen();
}

// Lo zoom ha due parti: durante il gesto la foto si ingrandisce con una trasformazione (fluida, ma WebKit ingrandisce
// quello che ha già disegnato: sfocato); appena si ferma prende davvero quella misura e viene ridisegnata nitida.
// img._size = quante volte è già grande l'elemento; il resto lo mette la trasformazione.
function place(img) {
  img.style.transform = `translate(${S.tx}px, ${S.ty}px) scale(${S.scale / (img._size || 1)})`;
}
function resize(img, size) {
  if ((img._size || 1) === size) return;
  img._size = size;
  const side = `${(1 - size) * 50}%`;
  Object.assign(img.style, size === 1 ? { width: "", height: "", inset: "" } : { width: `${size * 100}%`, height: `${size * 100}%`, inset: `${side} auto auto ${side}` });
  place(img);
}

let sharpTimer = 0;
// a foto ferma: misura definitiva e, se è ingrandita, l'originale al posto dell'anteprima
// (a foto intera l'anteprima basta: misurato sullo schermo, l'originale non aggiunge dettaglio visibile)
function sharpen() {
  clearTimeout(sharpTimer);
  sharpTimer = setTimeout(() => {
    const img = S && $(".v-img", root);
    if (!img) return;
    if (touching || glideRaf || img.classList.contains("animating")) return sharpen();
    resize(img, Math.max(1, S.scale));
    if (S.scale > 1.05) loadFull();
  }, 160);
}

function animateZoom() {
  const img = $(".v-img", root);
  if (img) { img.classList.add("animating"); clearTimeout(animateZoom.t); animateZoom.t = setTimeout(() => $(".v-img", root)?.classList.remove("animating"), 300); }
  applyZoom();
}

// fine gesto: zoom e posizione tornano dentro i limiti con un'animazione
function settle() {
  if (!S) return;
  const ns = Math.min(ZMAX, Math.max(1, S.scale));
  if (ns !== S.scale) { S.tx *= ns / S.scale; S.ty *= ns / S.scale; S.scale = ns; }
  animateZoom();
}

function stopGlide() { cancelAnimationFrame(glideRaf); glideRaf = 0; }

// dopo aver spostato la foto ingrandita con un dito, continua a scorrere rallentando (come nelle app del telefono)
function glide(vx, vy) {
  stopGlide();
  const b0 = bounds();
  if (Math.abs(S.tx) > b0.mx + 0.5 || Math.abs(S.ty) > b0.my + 0.5 || Math.hypot(vx, vy) < 0.12) return settle();
  let prev = performance.now();
  const tick = (now) => {
    if (!S) return;
    const dt = Math.min(32, now - prev); prev = now;
    S.tx += vx * dt; S.ty += vy * dt;
    const k = Math.pow(0.994, dt); vx *= k; vy *= k;
    const bd = bounds();
    if (Math.abs(S.tx) > bd.mx) { S.tx = Math.sign(S.tx) * bd.mx; vx = 0; }
    if (Math.abs(S.ty) > bd.my) { S.ty = Math.sign(S.ty) * bd.my; vy = 0; }
    applyZoom(true);
    glideRaf = Math.hypot(vx, vy) > 0.02 ? requestAnimationFrame(tick) : 0;
  };
  glideRaf = requestAnimationFrame(tick);
}

async function toggleFav() {
  const i = cur(), v = L.f[i] ? 0 : 1;
  L.f[i] = v;
  $('[data-a="fav"]', root).innerHTML = icon("heart", 20, !!v);
  $('[data-a="fav"]', root).classList.toggle("on", !!v);
  try { await api.post("/api/assets/favorite", { ids: [L.id[i]], value: v }); } catch (e) { toast(e.message); }
}

function toggleInfo() {
  if ($(".v-stage", root) === document.fullscreenElement) return; // lì il pannello non c'è
  S.info = !S.info;
  try { localStorage.setItem("lollos-info", S.info ? "1" : "0"); } catch {}
  const el = $(".v-info", root);
  el.hidden = !S.info;
  if (S.info) {
    el.classList.add("opening");
    setTimeout(() => el.classList.remove("opening"), 450);
    renderInfo();
  } else { miniMap?.remove(); miniMap = null; }
}

function edit() {
  const d = active();
  if (!d) return toast(tr("Un attimo, sto ancora caricando i dati della foto"));
  // piena risoluzione se il disco è collegato e il browser sa leggere il formato; altrimenti l'anteprima
  const direct = d.available && d.kind === "image" && ["jpg", "jpeg", "png", "webp"].includes(d.ext);
  openEditor({ id: d.id, name: d.name, src: direct ? `/api/original/${d.id}` : `/api/preview/${d.id}`,
    note: direct ? "" : d.available ? tr("Per i RAW lavoro sull'anteprima sviluppata (2560 px).") : tr("Disco scollegato: lavoro sull'anteprima (2560 px).") });
}

function closePano() {
  if (!S?.pano) return;
  S.pano.destroy?.();
  S.pano = null;
  $(".v-pano", root)?.remove();
  root.classList.remove("pano");
  $('[data-a="pano"]', root)?.classList.remove("on");
}

// c'è qualcosa da esplorare: il file dice quanta sfera copre, oppure è un panorama davvero allungato
function isPano(i) {
  if (subtypeIs(i, "pano360")) return true;
  const r = L.w[i] / L.h[i];
  return subtypeIs(i, "pano") && (r >= 1.3 || r <= 1 / 1.3);
}

async function togglePano() {
  if (S.pano) return closePano();
  closePlayer();
  const i = cur(), id = S.override ?? L.id[i], el = h("div", { class: "v-pano" });
  const mine = (S.pano = {}); // già "aperta" mentre arrivano i dati: un secondo clic la chiude
  $(".v-media", root).append(el);
  $('[data-a="pano"]', root).classList.add("on");
  root.classList.add("pano");
  let gpano = null;
  if (subtypeIs(i, "pano360")) { try { gpano = await api.get(`/api/pano/${id}`); } catch { gpano = undefined; } }
  if (S?.pano !== mine) return;
  S.pano = openPano(el, {
    sources: [`/api/preview/${id}`, `/api/original/${id}`], // prima l'anteprima, subito; poi la piena risoluzione
    geo: geometry(L.w[i], L.h[i], gpano),
    onError: () => { closePano(); toast(tr("Vista panoramica non disponibile")); },
  });
}

function startSlideshow() {
  if (player?.loop) closePlayer();
  root.requestFullscreen?.().catch(() => {});
  $('[data-a="slide"]', root).innerHTML = icon("pause", 20);
  root.classList.add("slideshow");
  S.slide = setInterval(() => { if (!player || player.video.ended) step(1); }, 4000);
}
// Esc esce dallo schermo intero senza passare da qui: anche la presentazione finisce, non continua in finestra
document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement) stopSlideshow(); });
function stopSlideshow() {
  if (!S?.slide) return;
  clearInterval(S.slide); S.slide = null;
  root.classList.remove("slideshow");
  const b = $('[data-a="slide"]', root); if (b) b.innerHTML = icon("play", 20);
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
}

// ---------------------------------------------------------------- pannello info
let miniMap = null;

function renderInfo() {
  const el = $(".v-info", root), d = S.detail;
  if (!d) { if (!el.children.length) el.innerHTML = `<p class="muted pad">${tr("Carico…")}</p>`; return; }
  const a = active();
  el.classList.remove("stale");
  const ts = d.taken_at ? Date.parse(d.taken_at + "Z") / 1000 : null;
  const srcNote = { name: tr("data ricavata dal nome del file"), folder: tr("data ricavata dalla cartella"), mtime: tr("data di modifica del file") }[d.taken_src];
  const mp = a.width && a.height ? `${((a.width * a.height) / 1e6).toLocaleString(locale, { maximumFractionDigits: 1 })} MP · ${a.width} × ${a.height}` : "";
  const cam = [d.make, d.model].filter(Boolean).join(" ").replace(/^(\w+) \1/i, "$1");
  const shot = [d.fnumber ? `ƒ/${d.fnumber}` : "", d.exposure ? (d.exposure >= 1 ? `${d.exposure} s` : `1/${Math.round(1 / d.exposure)} s`) : "", d.focal ? `${Math.round(d.focal * 10) / 10} mm` : "", d.iso ? `ISO ${d.iso}` : ""].filter(Boolean).join(" · ");
  const row = (ic, main, sub) => `<div class="i-row">${icon(ic, 20)}<div><div class="i-main">${main}</div>${sub ? `<div class="i-sub">${sub}</div>` : ""}</div></div>`;
  let html = `<div class="i-head"><h2>${tr("Informazioni")}</h2><button class="v-btn dark" data-a="info" aria-label="${tr("Chiudi")}">${icon("x", 20)}</button></div>`;
  if (ts) html += row("calendar", `<a href="#" data-go="${dateHash()}" title="${tr("Vai a questo giorno nella timeline")}">${esc(fmt.full(ts))}</a>`, `${fmt.time(ts)}${srcNote ? " · " + srcNote : ""}`);
  html += row("photo", esc(a.name), [mp, fmt.bytes(a.size), d.duration ? fmt.dur(d.duration) : ""].filter(Boolean).join(" · "));
  html += row("folder", `<a href="#" data-go="#/cartella/${encodeURIComponent(d.folder)}">${esc(d.folder || tr("Foto"))}</a>`, "");
  if (cam) html += row("camera", esc(cam), esc([d.lens, shot].filter(Boolean).join(" · ")));
  if (d.city) html += row("pin", `<a href="#" data-go="#/luogo/city/${encodeURIComponent(d.city + "|" + d.country)}">${esc(d.city)}</a>${d.district ? ` – ${esc(d.district)}` : ""}`, esc([d.admin, d.country].filter(Boolean).join(", ")));
  if (d.lat != null) {
    // indirizzo: compare se è già stato chiesto; altrimenti un pulsante, perché per trovarlo le coordinate
    // di questa foto vanno inviate a OpenStreetMap (solo quando lo premi tu)
    html += d.address
      ? `<div class="i-addr"><div class="i-addr-text">${d.address.name ? `<b>${esc([d.address.name, d.address.city].filter(Boolean).join(", "))}</b>` : ""}<span>${esc(d.address.text)}</span></div><button class="i-addr-copy" data-copyaddr title="${tr("Copia l'indirizzo")}" aria-label="${tr("Copia l'indirizzo")}">${icon("copy", 14)}</button></div>`
      : `<button class="i-addr-ask" data-askaddr title="${tr("Invia a OpenStreetMap solo le coordinate di questa foto")}">${icon("search", 14)} ${tr("Mostra indirizzo")}</button>`;
    html += `<div class="i-map" id="i-map"></div>`;
  }
  const canAddFace = d.kind !== "video";
  if (d.faces.length || canAddFace) {
    html += `<h3>${tr("Persone")}</h3><div class="i-faces">` + d.faces.map((f) =>
      `<div class="face-chip-wrap"><button class="face-chip" data-face="${f.id}" data-person="${f.person_id || ""}" data-named="${f.name ? 1 : ""}" title="${f.name ? tr("Apri {name}", { name: esc(f.name) }) : tr("Dai un nome")}"><img src="/api/face/${f.id}" alt=""><span>${f.name ? esc(f.name) : f.person_id ? tr("Senza nome") : tr("Chi è?")}</span></button>` +
      `<button class="face-x" data-unface="${f.id}" title="${tr("Non è una persona di questa foto")}" aria-label="${tr("Togli")}">${icon("x", 12)}</button></div>`).join("") +
      (canAddFace ? `<button class="face-chip face-add" data-addface title="${tr("Disegna un riquadro sulla foto attorno alla persona che manca")}"><span class="face-add-ic">${icon("plus", 24)}</span><span>${tr("Aggiungi")}</span></button>` : "") + `</div>`;
  }
  if (d.stack.length > 1) {
    const on = S.override ?? d.id;
    html += `<h3>${tr("Versioni dello stesso scatto")} · ${d.stack.length}</h3><div class="i-versions">` + d.stack.map((v) =>
      `<button class="i-version${v.id === on ? " on" : ""}" data-variant="${v.id}" data-kind="${v.kind}"><span class="i-version-dot"></span><span><b>${esc(v.label || v.name)}</b><small>${esc(v.name)} · ${fmt.bytes(v.size)}</small></span></button>`).join("") + `</div>`;
  }

  if (d.tags?.length) html += `<h3>${tr("Categorie")}</h3><div class="i-stack">` + d.tags.map((t) => `<a class="chip" href="#" data-go="#/cosa/${t.key}">${esc(t.label)}</a>`).join("") + `</div>`;
  if (d.text) html += `<h3>${tr("Testo nella foto")}</h3><div class="i-text" tabindex="0">${esc(d.text)}</div><div class="i-stack"><button class="chip" data-copytext>${icon("copy", 14)} ${tr("Copia il testo")}</button></div>`;
  if (d.albums.length) html += `<h3>${tr("Album")}</h3><div class="i-stack">` + d.albums.map((a) => `<a class="chip" href="#" data-go="#/album/${a.id}">${esc(a.name)}</a>`).join("") + `</div>`;
  html += `<div class="i-actions"><button class="btn" data-go="#/simili/${d.id}">${icon("sparkle", 16)} ${tr("Trova foto simili")}</button></div>`;
  if (!d.available) html += `<p class="muted pad">${tr("L'originale è sull'hard disk, ora scollegato.")}</p>`;
  el.innerHTML = html;
  el.onclick = (e) => {
    const g = e.target.closest("[data-go]");
    if (g) { e.preventDefault(); go(g.dataset.go); return; }
    if (e.target.closest("[data-askaddr]")) { askAddress(e.target.closest("[data-askaddr]")); return; }
    if (e.target.closest("[data-copyaddr]")) {
      const a = [d.address.name, d.address.text].filter(Boolean).join("\n");
      navigator.clipboard?.writeText(a).then(() => toast(tr("Indirizzo copiato")), () => toast(tr("Copia non riuscita")));
      return;
    }
    if (e.target.closest("[data-copytext]")) { navigator.clipboard?.writeText(d.text).then(() => toast(tr("Testo copiato")), () => toast(tr("Copia non riuscita"))); return; }
    if (e.target.closest("[data-addface]")) { startFaceDraw(); return; }
    const un = e.target.closest("[data-unface]");
    if (un) { removeFace(+un.dataset.unface); return; }
    const face = e.target.closest("[data-face]");
    if (face) {
      if (face.dataset.person && face.dataset.named) go(`#/persona/${face.dataset.person}`);
      else nameDialog(+face.dataset.face, face.dataset.person ? +face.dataset.person : null);
      return;
    }
    const v = e.target.closest("[data-variant]");
    if (v) switchVersion(+v.dataset.variant, v.dataset.kind);
  };
  miniMap?.remove(); miniMap = null;
  if (d.lat != null && window.L) {
    const Lf = window.L;
    miniMap = Lf.map("i-map", { zoomControl: false, attributionControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false }).setView([d.lat, d.lon], 13);
    baseTiles().addTo(miniMap);
    Lf.circleMarker([d.lat, d.lon], { radius: 7, color: "#fff", weight: 2, fillColor: "#4b5fe0", fillOpacity: 1 }).addTo(miniMap);
    // la mappa si apre con questa foto selezionata (segnaposto evidenziato e scheda), non solo centrata qui
    $("#i-map").onclick = () => go(`#/mappa/${d.lat.toFixed(5)},${d.lon.toFixed(5)},17/${L.id[cur()]}`);
  }
}

async function askAddress(btn) {
  const d = S?.detail;
  if (!d) return;
  btn.disabled = true;
  btn.classList.add("busy");
  btn.innerHTML = `${icon("search", 14)} ${tr("Cerco l'indirizzo…")}`;
  try {
    const a = await api.post(`/api/address/${d.id}`);
    if (!S || S.detail !== d) return;
    d.address = a;
    renderInfo();
  } catch (e) {
    toast(e.message, 5000);
    if (btn.isConnected) { btn.disabled = false; btn.classList.remove("busy"); btn.innerHTML = `${icon("search", 14)} ${tr("Mostra indirizzo")}`; }
  }
}

// Mappa di base OpenStreetMap (serve internet solo per lo sfondo; col tema scuro la inverto via CSS).
// - All'ultimo livello di zoom ingrandisco i riquadri del livello 18: quelli del 19 OpenStreetMap spesso li
//   disegna solo su richiesta, e possono arrivare dopo molti secondi o non arrivare affatto.
// - Un riquadro che non arriva viene richiesto di nuovo da solo (Leaflet non lo farebbe più). Intanto, e se
//   alla fine non arriva, resta visibile quello del livello precedente ingrandito, invece di un buco.
const TILE_RETRY = [1500, 4000, 10000];
let Tiles = null;
export function baseTiles(opts = {}) {
  const Lf = window.L;
  Tiles ??= Lf.TileLayer.extend({
    _tileReady(coords, err, tile) {
      if (err && tile && this._map) {
        const n = (tile._tries = (tile._tries || 0) + 1), key = this._tileCoordsToKey(coords);
        if (n <= TILE_RETRY.length) {
          setTimeout(() => {
            if (this._map && this._tiles[key]?.el === tile) tile.src = this.getTileUrl(this._wrapCoords(coords));
          }, TILE_RETRY[n - 1]);
        } else tile.style.visibility = "hidden";
        return; // non lo segno come caricato: così Leaflet non toglie il riquadro del livello sotto
      }
      return Lf.TileLayer.prototype._tileReady.call(this, coords, err, tile);
    },
  });
  return new Tiles("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, maxNativeZoom: 18, ...opts });
}

async function removeFace(faceId) {
  const f = S.detail.faces.find((x) => x.id === faceId);
  const ok = await dialog({ title: tr("Togliere il volto?"), body: h("div", {},
    h("div", { class: "face-big" }, h("img", { src: `/api/face/${faceId}`, alt: "" })),
    h("p", {}, f?.name ? tr("“{name}” non comparirà più tra le persone di questa foto. La foto resta com'è.", { name: f.name }) : tr("Questo volto non comparirà più tra le persone di questa foto. La foto resta com'è."))),
    actions: [{ label: tr("Annulla"), value: false }, { label: tr("Togli"), value: true, primary: true }] });
  if (!ok) return;
  try {
    await api.post(`/api/faces/${faceId}`, { ignore: true });
    S.detail = await api.get(`/api/asset/${S.detail.id}`);
    renderInfo();
  } catch (e) { toast(e.message); }
}

// ---------------------------------------------------------------- aggiungere a mano una persona
// Si disegna un riquadro sulla foto attorno alla persona che il riconoscimento non ha trovato (di profilo,
// di spalle, in ombra, troppo piccola), poi si sceglie chi è. I volti già presenti restano visibili come guida.
function startFaceDraw() {
  const d = S?.detail;
  if (!d || d.kind === "video") return;
  if (S.override != null) switchVersion(d.id, d.kind); // i volti stanno sulla versione principale dello scatto
  stopSlideshow();
  closePano();
  closePlayer();
  endFaceDraw();
  const img = $(".v-img", root);
  if (!img) return;
  S.scale = 1; S.tx = S.ty = 0; applyZoom(); // si disegna sulla foto intera
  const frame = h("div", { class: "v-draw-frame" });
  for (const f of d.faces) {
    frame.append(h("div", { class: "v-draw-face", style: box(f) }, h("span", {}, f.name || (f.person_id ? tr("Senza nome") : tr("Chi è?")))));
  }
  const rect = h("div", { class: "v-draw-rect", hidden: true });
  frame.append(rect);
  const layer = h("div", { class: "v-draw" }, frame,
    h("div", { class: "v-draw-hint" },
      h("span", {}, tr("Trascina un riquadro attorno alla persona da aggiungere")),
      h("button", { class: "btn", onclick: (e) => { e.stopPropagation(); endFaceDraw(); } }, tr("Annulla"))));
  $(".v-stage", root).append(layer);
  root.classList.add("drawing");
  S.draw = { layer, frame, rect, img };
  layoutFaceDraw();
  if (!img.naturalWidth) img.addEventListener("load", layoutFaceDraw, { once: true });

  let start = null;
  const pt = (e) => {
    const r = frame.getBoundingClientRect();
    return { x: Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), y: Math.min(1, Math.max(0, (e.clientY - r.top) / r.height)), r };
  };
  const sel = (a, b) => ({ x1: Math.min(a.x, b.x), y1: Math.min(a.y, b.y), x2: Math.max(a.x, b.x), y2: Math.max(a.y, b.y) });
  layer.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest(".v-draw-hint") || !img.naturalWidth) return;
    e.preventDefault(); e.stopPropagation();
    start = pt(e);
    Object.assign(rect.style, box({ x1: start.x, y1: start.y, x2: start.x, y2: start.y }));
    rect.hidden = false;
    try { layer.setPointerCapture(e.pointerId); } catch {}
  });
  layer.addEventListener("pointermove", (e) => {
    if (!start) return;
    e.stopPropagation();
    Object.assign(rect.style, box(sel(start, pt(e))));
  });
  const end = (e) => {
    if (!start) return;
    e.stopPropagation();
    const p = pt(e), b = sel(start, p);
    start = null;
    // un clic o un riquadro minuscolo (meno di 12 punti sullo schermo) non conta
    if ((b.x2 - b.x1) * p.r.width < 12 || (b.y2 - b.y1) * p.r.height < 12) { rect.hidden = true; return; }
    addFaceDialog(b);
  };
  layer.addEventListener("pointerup", end);
  layer.addEventListener("pointercancel", () => { start = null; rect.hidden = true; });
}

// posizione di un riquadro normalizzato (0..1) dentro la cornice della foto
function box(f) {
  return { left: `${f.x1 * 100}%`, top: `${f.y1 * 100}%`, width: `${(f.x2 - f.x1) * 100}%`, height: `${(f.y2 - f.y1) * 100}%` };
}

// la cornice coincide con la parte di schermo occupata davvero dalla foto
function layoutFaceDraw() {
  const dr = S?.draw;
  if (!dr || !dr.img.naturalWidth) return;
  const r = shownRect(dr.img), st = $(".v-stage", root).getBoundingClientRect();
  Object.assign(dr.frame.style, { left: `${r.left - st.left}px`, top: `${r.top - st.top}px`, width: `${r.width}px`, height: `${r.height}px` });
}
addEventListener("resize", () => { if (S?.draw) layoutFaceDraw(); });

function endFaceDraw() {
  if (!S?.draw) return;
  S.draw.layer.remove();
  S.draw = null;
  root.classList.remove("drawing");
}

// anteprima del riquadro disegnato, ritagliata dalla foto mostrata (quadrata e con un po' di margine, come i volti)
function cropPreview(img, b) {
  const nw = img.naturalWidth, nh = img.naturalHeight;
  const cx = ((b.x1 + b.x2) / 2) * nw, cy = ((b.y1 + b.y2) / 2) * nh;
  const side = Math.max((b.x2 - b.x1) * nw, (b.y2 - b.y1) * nh) * 1.3;
  const c = h("canvas", { width: 240, height: 240 });
  try {
    c.getContext("2d").drawImage(img, cx - side / 2, cy - side / 2, side, side, 0, 0, 240, 240);
    return c.toDataURL("image/jpeg", 0.85);
  } catch { return null; }
}

async function addFaceDialog(b) {
  const dr = S.draw, d = S.detail;
  const { people } = await api.get("/api/people?hidden=1");
  const named = people.filter((p) => p.name);
  const src = cropPreview(dr.img, b);
  const input = h("input", { class: "input", type: "text", list: "people-names-add", placeholder: tr("Nome della persona") });
  const body = h("div", {},
    src ? h("div", { class: "face-big" }, h("img", { src, alt: "" })) : null,
    input, h("datalist", { id: "people-names-add" }, named.map((p) => h("option", { value: p.name }))));
  const res = await dialog({ title: tr("Chi è?"), body, actions: [{ label: tr("Annulla"), value: null }, { label: tr("Aggiungi"), value: () => input.value.trim(), primary: true }] });
  if (!S || S.draw !== dr || S.detail !== d) return; // nel frattempo la foto è cambiata
  if (!res) { dr.rect.hidden = true; return; } // annullato: si può disegnare di nuovo
  try {
    const match = named.find((p) => p.name.toLowerCase() === res.toLowerCase());
    const out = await api.post(`/api/asset/${d.id}/faces`, { ...b, ...(match ? { person_id: match.id } : { new_name: res }) });
    if (!S || S.detail !== d) return;
    endFaceDraw();
    S.detail = await api.get(`/api/asset/${d.id}`);
    renderInfo();
    toast(out.detected ? tr("Persona aggiunta: {name}", { name: res }) : tr("Persona aggiunta: {name} (volto non riconoscibile, vale solo per questa foto)", { name: res }), 4000);
  } catch (e) { toast(e.message, 5000); dr.rect.hidden = true; }
}

async function nameDialog(faceId, personId) {
  const { people } = await api.get("/api/people?hidden=1");
  const named = people.filter((p) => p.name);
  const input = h("input", { class: "input", type: "text", list: "people-names", placeholder: tr("Nome della persona") });
  const body = h("div", {},
    h("div", { class: "face-big" }, h("img", { src: `/api/face/${faceId}`, alt: "" })),
    input, h("datalist", { id: "people-names" }, named.map((p) => h("option", { value: p.name }))));
  const res = await dialog({ title: tr("Chi è?"), body, actions: [{ label: tr("Annulla"), value: null }, { label: tr("Salva"), value: () => input.value.trim(), primary: true }] });
  if (!res) return;
  try {
    const match = named.find((p) => p.name.toLowerCase() === res.toLowerCase());
    if (match) await api.post(`/api/faces/${faceId}`, { person_id: match.id });
    else if (personId) await api.post(`/api/people/${personId}`, { name: res }); // dà il nome a tutto il gruppo
    else await api.post(`/api/faces/${faceId}`, { new_name: res });
    S.detail = await api.get(`/api/asset/${S.detail.id}`);
    renderInfo();
  } catch (e) { toast(e.message); }
}

