// Fondamenta condivise: DOM, API, libreria in memoria, formati, icone, dialoghi.
import { locale, plural, tr } from "./i18n.js";
export { locale, tr };

export const $ = (sel, el = document) => el.querySelector(sel);
export const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null && c !== false) el.append(c.nodeType ? c : document.createTextNode(c));
  return el;
}

export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------------------------------------------------------------- API
async function req(method, url, body) {
  const r = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r.json();
}
export const api = {
  get: (u) => req("GET", u),
  post: (u, b = {}) => req("POST", u, b),
  del: (u) => req("DELETE", u),
};

// ---------------------------------------------------------------- libreria in memoria
// Colonne parallele: l'elemento i ha id L.id[i], data L.t[i], ecc. Ordinate dalla più recente.
export const L = { n: 0, id: [], t: [], w: [], h: [], k: [], d: [], f: [], lat: [], lon: [], p: [], fo: [], s: [], sub: [], m: [], th: [], places: [], folders: [], subtypes: [], pos: new Map(), loadedAt: 0 };

export async function loadLibrary() {
  const data = await api.get("/api/library");
  Object.assign(L, data);
  L.n = L.id.length;
  L.pos = new Map();
  for (let i = 0; i < L.n; i++) L.pos.set(L.id[i], i);
  L.loadedAt = Date.now();
  // impronta della libreria: cambia se cambiano foto, miniature pronte, preferiti o luoghi
  let s = L.n;
  for (let i = 0; i < L.n; i++) s = (Math.imul(s, 31) + L.id[i] * 7 + (L.th[i] ? 3 : 0) + (L.f[i] ? 5 : 0) + L.p[i]) | 0;
  L.sig = s;
  return L;
}
export const all = () => Array.from({ length: L.n }, (_, i) => i);
// fuori dalla home: cartelle indicate in Impostazioni, visibili da Cartelle e ricerca
export const inTimeline = (i) => !L.folder_out?.[L.fo[i]];
// dove sta l'elemento i nella libreria: il suo giorno nella timeline (o nella sua cartella, se è fuori dalla home)
export const dayHash = (i) => inTimeline(i) ? `#/foto/${L.id[i]}` : `#/cartella/${encodeURIComponent(L.folders[L.fo[i]])}/${L.id[i]}`;
export const where = (fn) => { const out = []; for (let i = 0; i < L.n; i++) if (fn(i)) out.push(i); return out; };
export const fromIds = (ids) => ids.map((id) => L.pos.get(id)).filter((i) => i !== undefined);
export const byDate = (idx) => idx.slice().sort((a, b) => a - b); // gli indici seguono già l'ordine per data
export const subtypeIs = (i, name) => L.sub[i] >= 0 && L.subtypes[L.sub[i]] === name;
export const placeOf = (i) => (L.p[i] >= 0 ? L.places[L.p[i]] : null); // [città, regione, paese, cc]

// ---------------------------------------------------------------- selezione
export const selection = {
  ids: new Set(), last: null, listeners: new Set(),
  toggle(id, on) { (on ?? !this.ids.has(id)) ? this.ids.add(id) : this.ids.delete(id); this.last = id; this.emit(); },
  set(ids, on) { for (const id of ids) on ? this.ids.add(id) : this.ids.delete(id); this.emit(); },
  clear() { if (this.ids.size) { this.ids.clear(); this.last = null; this.emit(); } },
  emit() { for (const fn of this.listeners) fn(); },
};

// ---------------------------------------------------------------- formati
const utc = { timeZone: "UTC" };
const F = {
  day: new Intl.DateTimeFormat(locale, { ...utc, weekday: "short", day: "numeric", month: "long" }),
  dayYear: new Intl.DateTimeFormat(locale, { ...utc, weekday: "short", day: "numeric", month: "long", year: "numeric" }),
  full: new Intl.DateTimeFormat(locale, { ...utc, weekday: "long", day: "numeric", month: "long", year: "numeric" }),
  time: new Intl.DateTimeFormat(locale, { ...utc, hour: "2-digit", minute: "2-digit" }),
  month: new Intl.DateTimeFormat(locale, { ...utc, month: "long", year: "numeric" }),
  short: new Intl.DateTimeFormat(locale, { ...utc, day: "2-digit", month: "2-digit" }),
  num: new Intl.NumberFormat(locale),
};
const thisYear = new Date().getFullYear();
export const fmt = {
  day(ts) { const d = new Date(ts * 1000); return (d.getUTCFullYear() === thisYear ? F.day : F.dayYear).format(d); },
  full: (ts) => F.full.format(new Date(ts * 1000)),
  time: (ts) => F.time.format(new Date(ts * 1000)),
  month: (ts) => F.month.format(new Date(ts * 1000)),
  year: (ts) => new Date(ts * 1000).getUTCFullYear(),
  short: (ts) => F.short.format(new Date(ts * 1000)),
  num: (n) => F.num.format(n),
  bytes(b) {
    if (!b) return "0 B";
    const u = ["B", "KB", "MB", "GB", "TB"]; const i = Math.min(u.length - 1, Math.floor(Math.log(b) / Math.log(1024)));
    return (b / 1024 ** i).toLocaleString(locale, { maximumFractionDigits: i > 1 ? 1 : 0 }) + " " + u[i];
  },
  dur(s) { s = Math.round(s); const m = Math.floor(s / 60); return m >= 60 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}` : `${m}:${String(s % 60).padStart(2, "0")}`; },
  eta(s) { if (s == null) return ""; if (s < 90) return tr("meno di 2 minuti"); if (s < 3600) return tr("circa {n} minuti", { n: Math.round(s / 60) }); return tr("circa {n} ore", { n: (s / 3600).toLocaleString(locale, { maximumFractionDigits: 1 }) }); },
  // avanzamento: "120 di 3.400"
  of: (done, total, show = fmt.num) => tr("{done} di {total}", { done: show(done), total: show(total) }),
  // data reale (non di scatto): giorno e mese, con l'anno solo se diverso da quello in corso
  dayMonth(ts) { const d = new Date(ts * 1000); return d.toLocaleDateString(locale, { day: "numeric", month: "long", ...(d.getFullYear() !== new Date().getFullYear() ? { year: "numeric" } : {}) }); },
  plural: (n, one, many) => `${F.num.format(n)} ${plural(n, one, many)}`,
};

// ---------------------------------------------------------------- icone (tratto, stile unico)
const P = {
  photo: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
  search: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
  map: '<polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/>',
  heart: '<path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>',
  folder: '<path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>',
  people: '<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  explore: '<circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/>',
  album: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  import: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  settings: '<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>',
  x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/><path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>',
  left: '<polyline points="15 18 9 12 15 6"/>',
  right: '<polyline points="9 18 15 12 9 6"/>',
  back: '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
  pano: '<path d="M3 6c6 2.4 12 2.4 18 0v12c-6-2.4-12-2.4-18 0z"/>',
  info: '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>',
  play: '<polygon points="6 3 20 12 6 21 6 3"/>',
  volume: '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"/>',
  mute: '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>',
  expand: '<path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/>',
  shrink: '<path d="M8 3v3a2 2 0 0 1-2 2H3m18 0h-3a2 2 0 0 1-2-2V3m0 18v-3a2 2 0 0 1 2-2h3M3 16h3a2 2 0 0 1 2 2v3"/>',
  pause: '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  hide: '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/>',
  moon: '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
  sun: '<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>',
  video: '<polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2"/>',
  phone: '<rect x="5" y="2" width="14" height="20" rx="2"/><line x1="12" y1="18" x2="12.01" y2="18"/>',
  menu: '<line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="18" x2="21" y2="18"/>',
  text: '<polyline points="4 7 4 4 20 4 20 7"/><line x1="9" y1="20" x2="15" y2="20"/><line x1="12" y1="4" x2="12" y2="20"/>',
  star: '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
  pin: '<path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/>',
  camera: '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>',
  calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>',
  layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  refresh: '<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>',
  merge: '<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/>',
  sparkle: '<path d="M12 3l1.9 5.6L19.5 10.5 13.9 12.4 12 18l-1.9-5.6L4.5 10.5l5.6-1.9z"/><path d="M19 3v4M17 5h4"/>',
  zoom: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/>',
  share: '<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/>',
  disk: '<line x1="22" y1="12" x2="2" y2="12"/><path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/><line x1="6" y1="16" x2="6.01" y2="16"/>',
};
export function icon(name, size = 20, fill = false) {
  return `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="${fill ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || ""}</svg>`;
}

// ---------------------------------------------------------------- avvisi e dialoghi
let toastTimer;
export function toast(msg, ms = 3200) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), ms);
}

// chiusura animata delle finestre di dialogo: dissolvenza dello sfondo e riquadro che rimpicciolisce
export function closeAnimated(root) {
  if (root.classList.contains("closing")) return;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) { root.remove(); return; }
  root.classList.add("closing");
  root.style.pointerEvents = "none";
  setTimeout(() => root.remove(), 190);
}
// dialog({title, body: Node|string, actions: [{label, value, primary, danger}]}) -> Promise<value|null>
export function dialog({ title, body, actions = [{ label: "OK", value: true, primary: true }], wide = false }) {
  return new Promise((resolve) => {
    const close = (v) => { closeAnimated(root); document.removeEventListener("keydown", onKey, true); resolve(v); };
    const onKey = (e) => {
      if (e.key === "Escape") { e.stopPropagation(); close(null); }
      // Invio in un campo di testo conferma, come ci si aspetta da qualsiasi finestra
      else if (e.key === "Enter" && !e.isComposing && box.contains(e.target) && e.target.matches?.("input:not([type=checkbox]):not([type=radio])")) {
        const primary = box.querySelector(".dialog-actions .btn.primary");
        if (primary) { e.preventDefault(); e.stopPropagation(); primary.click(); }
      }
    };
    const box = h("div", { class: "dialog" + (wide ? " wide" : ""), role: "dialog", "aria-modal": "true" },
      h("h2", {}, title),
      h("div", { class: "dialog-body" }, typeof body === "string" ? h("p", {}, body) : body),
      h("div", { class: "dialog-actions" }, actions.map((a) =>
        h("button", { class: "btn" + (a.primary ? " primary" : "") + (a.danger ? " danger" : ""), onclick: () => close(typeof a.value === "function" ? a.value() : a.value) }, a.label))));
    const root = h("div", { class: "dialog-backdrop", onmousedown: (e) => { if (e.target === root) close(null); } }, box);
    $("#dialog-root").append(root);
    document.addEventListener("keydown", onKey, true);
    (box.querySelector("input, select, textarea") || box.querySelector(".btn.primary") || box).focus?.();
  });
}

export async function prompt(title, { value = "", label = "", confirm = tr("Salva"), placeholder = "" } = {}) {
  const input = h("input", { class: "input", type: "text", value, placeholder });
  const form = h("form", { onsubmit: (e) => { e.preventDefault(); form.closest(".dialog").querySelector(".btn.primary").click(); } },
    label ? h("label", { class: "field-label" }, label) : null, input);
  const ok = await dialog({ title, body: form, actions: [{ label: tr("Annulla"), value: null }, { label: confirm, value: () => input.value.trim(), primary: true }] });
  return ok || null;
}

// riquadro del link con il pulsante Copia in evidenza (anche in Impostazioni → Condivisioni)
export function linkBox(link) {
  const copy = h("button", { class: "btn primary", html: `${icon("copy", 16)}<span>${tr("Copia")}</span>` });
  copy.onclick = async () => {
    try { await navigator.clipboard.writeText(link); } catch { const t = h("textarea", {}, link); document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); }
    copy.innerHTML = `${icon("check", 16)}<span>${tr("Copiato")}</span>`;
    setTimeout(() => (copy.innerHTML = `${icon("copy", 16)}<span>${tr("Copia")}</span>`), 2200);
  };
  return h("div", { class: "share-link" }, h("code", { title: link }, link.replace(/^https:\/\/(www\.)?/, "")), copy);
}

export const thumbUrl = (i) => `/api/thumb/${L.id[i]}`;
export const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
