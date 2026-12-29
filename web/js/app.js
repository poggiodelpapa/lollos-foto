// Guscio dell'app: navigazione, ricerca, selezione, stato del disco e dei lavori.
import { L, $, $$, h, api, fmt, icon, toast, dialog, esc, loadLibrary, selection, linkBox, closeAnimated } from "./core.js";
import { Grid } from "./grid.js";
import { openViewer, viewerOpen } from "./viewer.js";
import * as V from "./views.js";

const view = $("#view");
const NAV = [
  ["foto", "Foto", "photo"], ["esplora", "Esplora", "explore"], ["persone", "Persone", "people"], ["luoghi", "Luoghi", "pin"],
  ["mappa", "Mappa", "map"], ["preferiti", "Preferiti", "heart"], ["album", "Album", "album"], ["cartelle", "Cartelle", "folder"],
  null,
  ["duplicati", "Duplicati", "copy"], ["importa", "Importa", "import"], ["impostazioni", "Impostazioni", "settings"],
];
const GROUP = { cose: "esplora", cosa: "esplora", vicino: "luoghi", giorno: "foto", anno: "esplora", tipo: "esplora", persona: "persone", luogo: "luoghi", area: "mappa", cartella: "cartelle", nascoste: "impostazioni" };

let grid = null, cleanup = null, status = null, pageOpts = null, routeToken = 0;

// ---------------------------------------------------------------- contesto passato alle pagine
const ctx = {
  view,
  get status() { return status; },
  get grid() { return grid; },
  open: (items, pos) => openViewer(items, pos, { onChange: () => grid?.refreshTiles(), locate: (i) => grid?.revealItem(i) }),
  reload: () => route(true),
  selectAll: () => selectAll(),
  libraryChanged: async () => { await loadLibrary(); },
  startIndex: async () => { try { await api.post("/api/index/start"); toast("Indicizzazione avviata"); pollStatus(); } catch (e) { toast(e.message); } },
  // pagina standard: intestazione + griglia
  page({ title, subtitle, back, header, items, grouped = true, empty, albumId, focus, name, dayLinks = true }) {
    view.innerHTML = "";
    pageOpts = { albumId, title: name ?? title }; // title: anche nome proposto per lo zip da condividere
    if (title != null) {
      const backEl = back ? h("a", { class: "back", href: back === true ? "#" : back, "aria-label": "Indietro", html: icon("back", 20), onclick: back === true ? (e) => { e.preventDefault(); history.back(); } : null }) : null;
      view.append(h("div", { class: "page-head" }, h("div", {}, backEl, h("h1", {}, title),
        h("p", { class: "muted" }, subtitle ?? (items.length ? fmt.plural(items.length, "elemento", "elementi") : ""))),
        items.length > 1 ? h("div", { class: "head-actions" }, h("button", { class: "btn", title: "Seleziona tutti gli elementi mostrati (⌘A)", html: `${icon("check", 16)}<span>Seleziona tutto</span>`, onclick: selectAll })) : null));
    } else if (back) view.append(h("div", { class: "page-head slim" }, h("a", { class: "back", href: back, "aria-label": "Indietro", html: icon("back", 20) })));
    if (header) view.append(header);
    grid = new Grid(view, view, { items, grouped, empty, dayLinks, onOpen: (pos) => ctx.open(grid.items, pos) });
    grid.focus = focus != null ? L.pos.get(+focus) : undefined; // "vai alla data" dal visualizzatore
  },
};

// Ogni pagina riceve un contesto suo, che scrive a schermo solo finché è la pagina aperta. Molte aspettano il
// server: se intanto si passa altrove, la risposta in ritardo non deve comparire sopra la pagina nuova.
function pageCtx(token) {
  const live = () => token === routeToken, aside = h("div");
  return Object.create(ctx, {
    view: { get: () => (live() ? view : aside) },
    grid: { get: () => (live() ? grid : null) },
    page: { value: (o) => { if (live()) ctx.page(o); } },
  });
}

// ---------------------------------------------------------------- router
async function route(keepScroll = false, quiet = false) {
  cleanup?.(); cleanup = null; // prima di cambiare token: la pagina che si chiude vede ancora la vista vera
  const token = ++routeToken;
  const scroll = keepScroll ? view.scrollTop : 0;
  const [name = "foto", ...args] = location.hash.replace(/^#\/?/, "").split("/");
  const page = name || "foto";
  grid?.destroy(); grid = null;
  pageOpts = null;
  if (!keepScroll) selection.clear();
  view.className = quiet ? "quiet" : "";
  const active = GROUP[page] || page;
  $$("#nav a").forEach((a) => a.classList.toggle("on", a.dataset.page === active));
  if (page !== "cerca") $("#search-input").value = "";
  document.body.classList.remove("nav-open");
  const fn = V[page] || V.foto;
  // pagine che aspettano il server: dopo un attimo compare la barra di caricamento in alto
  const busy = setTimeout(() => token === routeToken && $("#content").classList.add("busy"), 180);
  try {
    const c = await fn(pageCtx(token), ...args);
    clearTimeout(busy);
    if (token === routeToken) $("#content").classList.remove("busy");
    if (token !== routeToken) { typeof c === "function" && c(); return; }
    cleanup = typeof c === "function" ? c : null;
  } catch (e) {
    clearTimeout(busy);
    if (token !== routeToken) return;
    $("#content").classList.remove("busy");
    console.error(e);
    view.innerHTML = `<div class="page-head"><div><h1>Qualcosa è andato storto</h1><p class="muted">${esc(e.message)}</p></div></div>`;
  }
  view.scrollTop = scroll;
  grid?.render();
  if (grid?.focus !== undefined) grid.scrollToItem(grid.focus);
}
window.addEventListener("hashchange", () => route());

// ---------------------------------------------------------------- navigazione e barra in alto
$("#nav").append(...NAV.map((n) => n ? h("a", { href: `#/${n[0]}`, dataset: { page: n[0] }, html: `${icon(n[2], 20)}<span>${n[1]}</span>` }) : h("hr")));
$("#menu-btn").innerHTML = icon("menu", 22);
$("#menu-btn").onclick = (e) => { e.stopPropagation(); document.body.classList.toggle("nav-open"); };
// menu laterale su schermo stretto: si chiude toccando fuori
document.addEventListener("click", (e) => {
  if (document.body.classList.contains("nav-open") && !e.target.closest("#sidebar")) document.body.classList.remove("nav-open");
});
$(".search-icon").innerHTML = icon("search", 18);
// appena si clicca nella barra il server prepara il modello di ricerca (dopo 15 minuti senza ricerche lo toglie
// dalla RAM e ricaricarlo richiede qualche secondo): mentre si scrive la frase, è già pronto
let lastWarm = 0;
$("#search-input").addEventListener("focus", () => {
  if (Date.now() - lastWarm < 60000) return;
  lastWarm = Date.now();
  api.post("/api/search/warm").catch(() => {});
});
$("#search-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("#search-input").value.trim();
  location.hash = q ? `#/cerca/${encodeURIComponent(q)}` : "#/foto";
  $("#search-input").blur();
});
// Nell'app macOS suona l'avviso di "comando non valido" per ogni tasto che la pagina non dichiara gestito, anche se
// l'ha usato. Lo dichiaro qui per tutti (visualizzatore, dialoghi, mappa…). Restano al sistema: campi e video, le
// scorciatoie, i tasti che scorrono la pagina o premono un pulsante, ed Esc a schermo intero (serve per uscirne).
window.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.("input, textarea, select, video, [contenteditable]")) return;
  if (e.key === "Escape" ? !document.fullscreenElement : e.key === "ArrowLeft" || e.key === "ArrowRight" || (e.key.length === 1 && e.key !== " ")) e.preventDefault();
  // frecce su/giù, Pagina su/giù, Inizio, Fine: se la tastiera non è su niente, scorrono la pagina; a foto aperta non servono
  if (document.activeElement !== document.body || $("#dialog-root").children.length) return;
  if (!viewerOpen()) view.focus({ preventScroll: true });
  else if (/^(Arrow|Page|Home|End)/.test(e.key)) e.preventDefault();
}, true);

document.addEventListener("keydown", (e) => {
  if (viewerOpen() || e.target.matches?.("input, textarea, select")) return;
  if (e.key === "/") { e.preventDefault(); $("#search-input").focus(); }
  if (e.key === "Escape") selection.clear();
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "a" && grid?.items.length) { e.preventDefault(); selectAll(); }
});

// tutti gli elementi della griglia mostrata (nella ricerca: quelli della scheda aperta); di nuovo, li toglie
function selectAll() {
  if (!grid) return;
  const ids = grid.items.map((i) => L.id[i]);
  selection.set(ids, !ids.every((id) => selection.ids.has(id)));
}

const isDark = () => document.documentElement.dataset.theme === "dark" || (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
const paintTheme = () => ($("#theme-btn").innerHTML = icon(isDark() ? "sun" : "moon", 20));
$("#theme-btn").onclick = () => {
  const next = isDark() ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("lollos-theme", next); } catch {}
  paintTheme();
};
paintTheme();

// ---------------------------------------------------------------- barra di selezione
const selBar = $("#selection-bar");
selection.listeners.add(() => {
  const n = selection.ids.size;
  selBar.hidden = !n;
  if (!n) return;
  selBar.innerHTML = "";
  selBar.append(...[
    h("button", { class: "icon-btn", "aria-label": "Annulla selezione", html: icon("x", 20), onclick: () => selection.clear() }),
    h("b", {}, fmt.plural(n, "selezionata", "selezionate")),
    h("span", { class: "v-spacer" }),
    h("button", { class: "btn", title: "Aggiungi ai preferiti", html: `${icon("heart", 16)}<span class="lbl">Preferiti</span>`, onclick: () => bulk("favorite", 1, "Aggiunte ai preferiti") }),
    h("button", { class: "btn", title: "Aggiungi a un album", html: `${icon("album", 16)}<span class="lbl">Aggiungi ad album</span>`, onclick: async () => { if (await V.addToAlbumDialog([...selection.ids])) selection.clear(); } }),
    pageOpts?.albumId ? h("button", { class: "btn", onclick: async () => { await api.post(`/api/albums/${pageOpts.albumId}`, { remove: [...selection.ids] }); selection.clear(); route(true); } }, "Togli dall'album") : null,
    h("button", { class: "btn", title: "Crea uno zip degli originali da mandare", html: `${icon("share", 16)}<span class="lbl">Condividi</span>`, onclick: shareSelected }),
    h("button", { class: "btn", title: "Nascondi dalla libreria", html: `${icon("hide", 16)}<span class="lbl">Nascondi</span>`, onclick: hideSelected })].filter(Boolean));
});

async function bulk(kind, value, msg) {
  const ids = [...selection.ids];
  await api.post(`/api/assets/${kind}`, { ids, value });
  if (kind === "favorite") for (const id of ids) { const i = L.pos.get(id); if (i !== undefined) L.f[i] = value; }
  selection.clear();
  grid?.refreshTiles();
  toast(msg);
}

// ---------------------------------------------------------------- condividi: zip in Download, poi SwissTransfer
// Finestra di dialogo "viva": titolo, contenuto e pulsanti cambiano mentre lo zip si crea e il link arriva.
function liveDialog() {
  const title = h("h2", {});
  const body = h("div", { class: "dialog-body" });
  const actions = h("div", { class: "dialog-actions" });
  const box = h("div", { class: "dialog", role: "dialog", "aria-modal": "true" }, title, body, actions);
  const root = h("div", { class: "dialog-backdrop" }, box);
  let onClose = null;
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  const close = () => { closeAnimated(root); document.removeEventListener("keydown", onKey, true); onClose?.(); };
  document.addEventListener("keydown", onKey, true);
  $("#dialog-root").append(root);
  return {
    set(t, nodes, btns) {
      title.textContent = t;
      body.replaceChildren(...nodes.filter(Boolean));
      actions.replaceChildren(...btns.filter(Boolean).map((b) => h("button", { class: "btn" + (b.primary ? " primary" : ""), html: b.html || esc(b.label), onclick: b.onclick })));
      (actions.querySelector(".btn.primary") || actions.querySelector(".btn"))?.focus();
    },
    box, close, set onClose(fn) { onClose = fn; },
  };
}

async function shareSelected() {
  const ids = [...selection.ids];
  let s;
  try { s = await api.post("/api/share/summary", { ids }); } catch (e) { toast(e.message); return; }
  if (!s.online) { await dialog({ title: "Collega l'hard disk", body: "Per creare lo zip servono gli originali, che sono sull'hard disk." }); return; }
  const def = (pageOpts?.title || "Foto").replace(/[“”"]/g, "").trim() || "Foto";
  const name = h("input", { class: "input", type: "text", value: def });
  const short = s.free != null && s.free < s.bytes + 200 * 2 ** 20;
  // oltre il limite di SwissTransfer lo zip si può ancora creare (per un altro servizio), ma non si apre la finestra
  const tooBig = s.limit && s.bytes > s.limit;
  const send = s.window && !tooBig;
  const chosen = await dialog({
    title: `Condividi ${fmt.plural(s.count, "elemento", "elementi")}`,
    body: h("div", {},
      h("p", { class: "muted" }, `Originali, ${fmt.bytes(s.bytes)}, con data e posizione dello scatto. ${send ? "Creo lo zip e apro SwissTransfer." : "Creo lo zip nella cartella Download."}`),
      h("label", { class: "field-label" }, "Nome dello zip"), name,
      tooBig ? h("p", { class: "small warn" }, `SwissTransfer accetta al massimo ${s.limit_label} per invio: togli qualche video o dividi la selezione in più invii.`) : null,
      short ? h("p", { class: "small warn" }, `Sul Mac restano solo ${fmt.bytes(s.free)} liberi: non bastano.`) : null),
    actions: [{ label: "Annulla", value: null }, { label: send ? "Crea e invia" : "Crea solo lo zip", value: () => name.value.trim() || def, primary: true }],
  });
  if (!chosen) return;
  let st;
  try { st = await api.post("/api/share/start", { ids, name: chosen }); } catch (e) { toast(e.message, 5000); return; }
  selection.clear();

  const d = liveDialog();
  const fill = h("i", { style: { width: "0%" } });
  const line = h("p", { class: "muted small" });
  let phase = "zip", timer = null;
  const stop = () => { clearInterval(timer); timer = null; };
  d.onClose = () => { stop(); if (phase === "zip") { api.post("/api/share/cancel"); toast("Zip annullato"); } };
  const reveal = { label: "Mostra nel Finder", onclick: () => api.post("/api/share/open") };
  const finish = { label: "Chiudi", onclick: () => d.close() };
  const sendWindow = async () => {
    try { st = await api.post("/api/share/send"); phase = "send"; draw(); }
    catch (e) { phase = "nowindow"; st.window_error = e.message; draw(); }
  };

  const draw = () => {
    if (phase === "zip") {
      const pct = st.bytes_total ? Math.round((100 * st.bytes_done) / st.bytes_total) : 0;
      fill.style.width = pct + "%";
      line.textContent = `${fmt.num(st.done)} di ${fmt.num(st.total)} · ${fmt.bytes(st.bytes_done)} di ${fmt.bytes(st.bytes_total)}`;
      d.set("Preparo lo zip…", [h("div", { class: "bar" }, fill), line], [{ label: "Interrompi", onclick: () => d.close() }]);
      if (st.running) return;
      if (!st.finished) {
        phase = "ended"; stop();
        return d.set(st.error ? "Zip non riuscito" : "Zip annullato", [h("p", { class: "muted" }, st.error || "Nessun file è stato lasciato in Download.")], [finish]);
      }
      const skipped = st.skipped.length ? h("p", { class: "small warn" }, `Non letti: ${st.skipped.length} (${st.skipped.slice(0, 3).join("; ")}).`) : null;
      line.textContent = "";
      if (send) { phase = "opening"; d.set("Apro SwissTransfer…", [skipped], [reveal]); sendWindow(); }
      else { phase = "nowindow"; draw(); }
      return;
    }
    if (st.link || st.share) {
      phase = "link"; stop();
      const sh = st.share || {};
      // logo sopra il titolo, come nella pagina finale di SwissTransfer
      d.box.classList.add("share-done");
      if (!d.box.querySelector(".share-logo")) d.box.prepend(h("img", { class: "share-logo", src: "img/logo-512.png", alt: "", onerror: (e) => e.target.remove() }));
      // lo zip è già su SwissTransfer: propongo di toglierlo da Download (nel Cestino, recuperabile)
      const trashed = () => h("p", { class: "muted small" }, "Zip spostato nel Cestino.");
      const trash = st.trashed ? trashed()
        : h("button", { class: "btn small ghost share-trash", html: `${icon("trash", 14)} Sposta lo zip nel Cestino · ${fmt.bytes(st.bytes_total)}`,
          onclick: async (e) => {
            const b = e.currentTarget;   // sostituisco solo il pulsante: logo e link non rifanno l'animazione
            b.disabled = true;
            try { st = await api.post("/api/share/trash"); b.replaceWith(trashed()); } catch (err) { toast(err.message, 5000); b.disabled = false; }
          } });
      return d.set("Link pronto", [
        h("p", { class: "muted" }, [st.name, fmt.plural(st.total, "elemento", "elementi"), sh.expires_ts ? `scade il ${fmt.dayMonth(sh.expires_ts)}` : null].filter(Boolean).join(" · ")),
        linkBox(st.link || sh.link),
        h("p", { class: "muted small" }, `Salvato in Impostazioni → Condivisioni${sh.expires_ts ? ", con la scadenza" : ""}.`), trash],
      [{ label: "Apri il link", onclick: () => window.open(st.link || sh.link, "_blank", "noopener") }, finish]);
    }
    if (phase === "nowindow") {
      stop();
      if (tooBig) return d.set("Zip pronto", [h("p", { class: "muted" }, `${st.name} (${fmt.bytes(st.bytes_total)}) è nella cartella Download. È più grande di quanto accetta SwissTransfer: usa un altro servizio o dividilo.`)],
        [finish, { ...reveal, primary: true }]);
      return d.set("Zip pronto", [h("p", { class: "muted" }, `${st.name} (${fmt.bytes(st.bytes_total)}) è nella cartella Download. ${st.window_error ? st.window_error + ". " : ""}“Apri SwissTransfer” lo mostra nel Finder e apre il sito nel browser.`)],
        [reveal, { label: "Apri SwissTransfer", primary: true, onclick: () => { api.post("/api/share/open", { site: true }); d.close(); } }]);
    }
    if (st.window === "closed") {
      phase = "closed";
      return d.set("Finestra chiusa", [h("p", { class: "muted" }, `Il trasferimento non è stato completato. ${st.name} è ancora nella cartella Download.`)],
        [finish, { label: "Riapri SwissTransfer", primary: true, onclick: sendWindow }]);
    }
    if (phase !== "send") return;
    d.set("Invio con SwissTransfer", [
      h("p", { class: "muted" }, "Completa l'invio nella finestra di SwissTransfer: quando il link è pronto, la finestra si chiude e il link compare qui."),
      h("div", { class: "share-wait" }, h("span", { class: "spinner" }), h("span", {}, `${st.name} · ${fmt.bytes(st.bytes_total)}`))],
      [reveal, finish]);
    phase = "waiting";
  };
  // mentre si aspetta il link controllo spesso: deve comparire appena la finestra di SwissTransfer si chiude
  const tick = async () => { try { st = await api.get("/api/share/status"); if (st.window === "closed" && phase === "closed") return; draw(); } catch {} };
  timer = setInterval(tick, 250);
  draw();
}

async function hideSelected() {
  const ids = [...selection.ids];
  const ok = await dialog({ title: `Nascondere ${fmt.plural(ids.length, "elemento", "elementi")}?`, body: "Spariscono dalla libreria ma i file restano intatti sul disco. Li ritrovi in Impostazioni → Elementi nascosti.", actions: [{ label: "Annulla", value: null }, { label: "Nascondi", value: true, primary: true }] });
  if (!ok) return;
  await api.post("/api/assets/hide", { ids, value: 1 });
  selection.clear();
  await loadLibrary();
  route(true);
}

// ---------------------------------------------------------------- stato (disco, lavori in corso)
let lastVersion = null, lastRunning = false, lastReload = 0, pollTimer = null;
const REFRESHABLE = new Set(["foto", "preferiti", "cartelle", "cartella", "luogo", "anno", "tipo", "giorno", "area", "esplora", "luoghi"]);

async function pollStatus() {
  clearTimeout(pollTimer);
  try {
    status = await api.get("/api/status");
    paintStatus();
    const j = status.job;
    const changed = lastVersion !== null && status.version !== lastVersion;
    const finished = lastRunning && !j.running;
    // durante l'indicizzazione ricarico la libreria ogni tanto, così le foto compaiono man mano. Ridisegno
    // solo le pagine fatte di sola griglia e solo se qualcosa è cambiato davvero, senza animazioni:
    // ricerche, persone, mappa e impostazioni non si rimescolano mentre le guardi.
    if ((finished || (changed && Date.now() - lastReload > 20000)) && !viewerOpen() && !selection.ids.size && !$("#dialog-root").children.length) {
      lastReload = Date.now();
      const before = L.sig;
      await loadLibrary();
      const page = location.hash.replace(/^#\/?/, "").split("/")[0] || "foto";
      if (L.sig !== before && REFRESHABLE.has(page) && !viewerOpen() && !selection.ids.size) route(true, true);
    }
    if (finished && j.kind === "index" && !j.failed) toast("Libreria aggiornata");
    if (finished && j.failed) toast(j.failed, 7000);
    lastVersion = status.version; lastRunning = j.running;
  } catch { status = null; $("#side-status").innerHTML = `<div class="disk off"><i></i>App non raggiungibile</div>`; }
  // a scheda nascosta non chiedo nulla: riparto appena torna visibile, con un controllo subito
  if (!document.hidden) pollTimer = setTimeout(pollStatus, status?.job.running ? 1500 : 6000);
}
document.addEventListener("visibilitychange", () => { if (document.hidden) clearTimeout(pollTimer); else pollStatus(); });

function paintStatus() {
  const s = status, j = s.job, el = $("#side-status");
  let html = `<div class="disk ${s.online ? "on" : "off"}" title="${esc(s.root)}"><i></i>${s.online ? "Disco collegato" : "Disco scollegato"}</div>`;
  if (j.running) {
    const pct = j.total ? Math.round((j.done / j.total) * 100) : 0;
    html += `<div class="job"><b>${esc(j.label)}</b><div class="bar"><i style="width:${pct}%"></i></div><small>${j.total ? (j.phase === "copy" ? `${fmt.bytes(j.done)} di ${fmt.bytes(j.total)}` : `${fmt.num(j.done)} di ${fmt.num(j.total)}`) : ""}${j.eta ? " · " + fmt.eta(j.eta) : ""}</small></div>`;
  } else if (s.online && s.counts.pending) {
    html += `<button class="btn small" id="side-index">${icon("refresh", 14)} Analizza ${fmt.num(s.counts.pending)} nuovi</button>`;
  } else if (s.online) {
    html += `<button class="btn small ghost" id="side-index">${icon("refresh", 14)} Aggiorna libreria</button>`;
  }
  html += `<small class="muted">${fmt.num(s.counts.photos)} foto · ${fmt.num(s.counts.videos)} video</small>`;
  el.innerHTML = html;
  const b = $("#side-index"); if (b) b.onclick = ctx.startIndex;
}

// ---------------------------------------------------------------- avvio
(async function start() {
  try {
    status = await api.get("/api/status");
    await loadLibrary();
  } catch (e) {
    view.innerHTML = `<div class="page-head"><div><h1>Impossibile caricare la libreria</h1><p class="muted">${esc(e.message)}</p></div></div>`;
  }
  lastVersion = status?.version ?? null; lastRunning = !!status?.job.running; lastReload = Date.now();
  await route();
  pollStatus();
})();
