// Player del visualizzatore: video con i comandi di Lollos al posto di quelli del browser.
// Quelli di WebKit (l'app macOS) mettono schermo intero e volume in alto, proprio sopra i pulsanti del visualizzatore.
import { h, $, fmt, icon, tr } from "./core.js";

// volume e muto valgono per tutti i video e restano da una volta all'altra
const sound = { volume: 1, muted: false };
try { Object.assign(sound, JSON.parse(localStorage.getItem("lollos-sound"))); } catch {}

/**
 * Crea il player (l'elemento da inserire nella pagina è `el`).
 * bar = con la barra dei comandi; onTap = clic sul video (di serie: play/pausa);
 * onReady = primo fotogramma pronto; onError = la sorgente non si carica o non si legge.
 */
export function openPlayer({ src, poster = null, loop = false, bar = true, onTap, onReady, onEnded, onError, onFullscreen }) {
  const video = h("video", { class: "v-video", autoplay: true, playsinline: true, loop, poster, src });
  Object.assign(video, sound);
  const el = h("div", { class: "v-player" }, video, h("span", { class: "spinner" }));
  let alive = true, raf = 0, target = null; // target = punto chiesto trascinando, finché il video non ci arriva
  const on = (names, fn) => { for (const n of names.split(" ")) video.addEventListener(n, () => alive && fn()); };

  const toggle = () => { if (video.paused) video.play().catch(() => {}); else video.pause(); };
  const mute = () => {
    video.muted = !video.muted;
    if (!video.muted && !video.volume) video.volume = 0.5; // riattivato con il volume a zero: resterebbe muto
  };
  // su un disco lento ogni salto costa: ne parte uno alla volta, sempre verso l'ultimo punto chiesto
  const seek = (t) => {
    if (!video.duration) return;
    target = Math.min(video.duration, Math.max(0, t));
    if (!video.seeking) video.currentTime = target;
  };

  let paint = () => {};
  if (bar) {
    const btn = (label, fn) => h("button", { class: "v-btn", "aria-label": label, onclick: fn });
    const range = (cls, label, fn) => h("input", { type: "range", class: cls, min: 0, max: 1, step: cls === "v-vol" ? 0.05 : "any", value: 0, "aria-label": label, oninput: (e) => fn(+e.target.value) });
    const set = (b, name, title) => { if (b.dataset.icon !== name) { b.dataset.icon = name; b.title = title; b.innerHTML = icon(name, 20); } };
    const fill = (r, k) => r.style.setProperty("--p", k || 0);
    const play = btn(tr("Riproduci o metti in pausa"), toggle), now = h("span", { class: "v-time" }), end = h("span", { class: "v-time" });
    const line = range("v-seek", tr("Posizione nel video"), (t) => { seek(t); paint(); });
    const vol = btn(tr("Attiva o disattiva l'audio"), mute);
    const level = range("v-vol", tr("Volume"), (x) => { video.volume = x; video.muted = !x; });
    const full = btn(tr("Schermo intero"), onFullscreen);
    const box = h("div", { class: "v-bar" }, play, now, line, end, vol, level, full);
    // usato un cursore col mouse, la tastiera torna al visualizzatore: le frecce cambiano foto, Spazio fa pausa
    box.addEventListener("pointerdown", (e) => { if (e.target.type === "range") addEventListener("pointerup", () => e.target.blur(), { once: true }); });
    el.append(box);

    paint = () => {
      const d = video.duration || 0, t = target ?? video.currentTime, time = fmt.dur(video.ended ? d : Math.floor(t));
      line.max = d || 1; line.value = t; fill(line, d && t / d);
      line.setAttribute("aria-valuetext", time);
      now.textContent = time; end.textContent = fmt.dur(d);
    };
    const paintButtons = () => {
      const silent = video.muted || !video.volume, wide = !!document.fullscreenElement;
      set(play, video.paused ? "play" : "pause", video.paused ? tr("Riproduci (Spazio)") : tr("Pausa (Spazio)"));
      set(vol, silent ? "mute" : "volume", silent ? tr("Attiva l'audio (M)") : tr("Disattiva l'audio (M)"));
      set(full, wide ? "shrink" : "expand", wide ? tr("Esci dallo schermo intero (Esc)") : tr("Schermo intero (doppio clic)"));
      level.value = silent ? 0 : video.volume; fill(level, +level.value);
    };
    on("play pause ended volumechange loadedmetadata", paintButtons);
    el.addEventListener("fullscreen", paintButtons);
    paintButtons();
    paint();
  }

  const tick = () => { paint(); raf = video.paused ? 0 : requestAnimationFrame(tick); };
  on("play pause ended loadedmetadata seeked", () => {
    el.classList.toggle("paused", video.paused);
    cancelAnimationFrame(raf);
    tick();
  });
  on("seeked", () => {
    if (target !== null && Math.abs(video.currentTime - target) > 0.05) video.currentTime = target;
    else target = null;
  });
  on("volumechange", () => {
    Object.assign(sound, { volume: video.volume, muted: video.muted });
    try { localStorage.setItem("lollos-sound", JSON.stringify(sound)); } catch {}
  });
  on("waiting", () => el.classList.add("waiting"));
  on("playing canplay", () => el.classList.remove("waiting"));
  on("loadeddata", () => { el.classList.add("ready"); onReady?.(); });
  on("ended", () => onEnded?.());
  on("error", () => onError?.());
  video.addEventListener("click", (e) => { if (e.pointerType !== "touch") (onTap || toggle)(); }); // col dito: mostra i comandi

  return {
    el, video, loop, toggle, mute,
    skip: (s) => seek((target ?? video.currentTime) + s),
    load(url) { el.classList.remove("ready"); video.src = url; },
    // togliere l'elemento non basta: finché ha una sorgente continua a scaricarla
    destroy() { alive = false; cancelAnimationFrame(raf); video.pause(); video.removeAttribute("src"); video.load(); el.remove(); },
  };
}

// a schermo intero si entra ed esce anche da fuori (Esc): il pulsante si aggiorna da qui
document.addEventListener("fullscreenchange", () => $(".v-player")?.dispatchEvent(new Event("fullscreen")));
