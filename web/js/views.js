// Le pagine dell'app. Ogni funzione riceve ctx = { view, page(), status } e disegna dentro #view.
import { L, $, $$, h, api, fmt, icon, toast, dialog, prompt, esc, all, where, inTimeline, fromIds, selection, subtypeIs, placeOf, loadLibrary, linkBox, dayHash as dayHashOf, locale, tr } from "./core.js";
import { baseTiles, openViewer, viewerOpen } from "./viewer.js";
import { Grid, topPlaces } from "./grid.js";
import { plural } from "./i18n.js";

const norm = (s) => s.normalize("NFD").replace(/\p{Mn}/gu, "").toLowerCase();
const withThumb = (items) => items.find((i) => L.th[i]) ?? items[0];
const cover = (i, cls = "") => (i !== undefined && L.th[i] ? `<img class="${cls}" src="/api/thumb/${L.id[i]}" alt="">` : `<span class="${cls} noimg"></span>`);

// ---------------------------------------------------------------- Foto (timeline)
export function foto(ctx, focus) {
  const head = h("div", {});
  const mem = memories();
  if (mem.length) {
    head.append(h("section", { class: "memories" },
      h("h2", { class: "section-title" }, tr("In questo giorno")),
      h("div", { class: "mem-row" }, mem.map((m) =>
        h("a", { class: "mem-card", href: `#/giorno/${m.year}`, html: `${cover(withThumb(m.items))}<span class="mem-label"><b>${m.ago === 1 ? tr("Un anno fa") : tr("{n} anni fa", { n: m.ago })}</b><small>${fmt.plural(m.items.length, "elemento", "elementi")}${m.place ? " · " + esc(m.place) : ""}</small></span>` })))));
  }
  if (!L.n) {
    head.append(h("div", { class: "welcome" },
      h("h1", {}, tr("Benvenuto in Lollos Foto")),
      h("p", {}, ctx.status?.online ? tr("La libreria è vuota: avvia l'indicizzazione per leggere le foto dal disco. Gli originali non vengono mai modificati.") : tr("Collega l'hard disk con le foto, o scegli la cartella in cui stanno, poi avvia l'indicizzazione.")),
      h("div", { class: "row" }, h("button", { class: "btn primary", disabled: !ctx.status?.online, onclick: () => ctx.startIndex() }, tr("Indicizza la libreria")),
        h("a", { class: "btn", href: "#/impostazioni" }, tr("Scegli la cartella")))));
  }
  ctx.page({ title: null, header: head, items: where(inTimeline), empty: "", focus, dayLinks: false });  // è già la timeline
}

function memories() {
  const now = new Date(), md = (now.getMonth() + 1) * 100 + now.getDate(), byYear = new Map();
  for (let i = 0; i < L.n; i++) {
    const d = new Date(L.t[i] * 1000);
    if (inTimeline(i) && (d.getUTCMonth() + 1) * 100 + d.getUTCDate() === md && d.getUTCFullYear() < now.getFullYear()) {
      const y = d.getUTCFullYear();
      if (!byYear.has(y)) byYear.set(y, []);
      byYear.get(y).push(i);
    }
  }
  return [...byYear].sort((a, b) => b[0] - a[0]).map(([year, items]) => ({ year, items, ago: now.getFullYear() - year, place: items.map(placeOf).find(Boolean)?.[0] }));
}

export function giorno(ctx, year) {
  const now = new Date(), md = (now.getMonth() + 1) * 100 + now.getDate();
  const items = where((i) => { const d = new Date(L.t[i] * 1000); return inTimeline(i) && d.getUTCFullYear() === +year && (d.getUTCMonth() + 1) * 100 + d.getUTCDate() === md; });
  ctx.page({ title: tr("In questo giorno, {year}", { year }), back: "#/foto", items });
}

// ---------------------------------------------------------------- semplici filtri
export const preferiti = (ctx) => ctx.page({ title: tr("Preferiti"), items: where((i) => L.f[i]), empty: tr("Nessun preferito. Apri una foto e premi il cuore (o il tasto F).") });

const TYPES = {
  video: [tr("Video"), (i) => L.k[i] === 1], pano: [tr("Panorami"), (i) => subtypeIs(i, "pano")], pano360: [tr("Foto a 360°"), (i) => subtypeIs(i, "pano360")],
  portrait: [tr("Ritratti"), (i) => subtypeIs(i, "portrait")], night: [tr("Foto notturne"), (i) => subtypeIs(i, "night")],
  motion: [tr("Motion Photo"), (i) => !!L.m[i]], screenshot: [tr("Screenshot"), (i) => subtypeIs(i, "screenshot")],
  raw: ["RAW", (i) => L.k[i] === 2 || L.s[i] > 1 && false], macro: [tr("Macro"), (i) => subtypeIs(i, "macro")],
  long_exposure: [tr("Lunghe esposizioni"), (i) => subtypeIs(i, "long_exposure")], whatsapp: ["WhatsApp", (i) => subtypeIs(i, "whatsapp")],
  nogps: [tr("Senza posizione"), (i) => L.lat[i] == null],
};
export function tipo(ctx, name) {
  const t = TYPES[name];
  if (!t) return ctx.page({ title: tr("Non trovato"), items: [] });
  ctx.page({ title: t[0], back: "#/esplora", items: where(t[1]) });
}

export async function simili(ctx, id) {
  const { ids } = await api.get(`/api/similar/${id}`);
  ctx.page({ title: tr("Foto simili"), back: true, items: fromIds([+id, ...ids]), grouped: false, empty: tr("Serve prima l'analisi delle foto (indicizzazione).") });
}

export function area(ctx, box) {
  const [s, w, n, e] = box.split(",").map(Number);
  ctx.page({ title: tr("Foto in quest'area"), back: "#/mappa", items: where((i) => L.lat[i] != null && L.lat[i] >= s && L.lat[i] <= n && L.lon[i] >= w && L.lon[i] <= e) });
}

// ---------------------------------------------------------------- Ricerca
const FILTER_ICON = { thing: "sparkle", date: "calendar", year: "calendar", month: "calendar", city: "pin", admin: "pin", country: "pin", person: "people", kind: "video", subtype: "photo", favorite: "heart" };

export async function cerca(ctx, q, mode) {
  q = decodeURIComponent(q || "");
  $("#search-input").value = q;
  ctx.view.innerHTML = `<div class="page-head"><h1>${tr("Cerco “{q}”…", { q: esc(q) })}</h1></div><div class="loading-bar"></div>`;
  let r;
  try { r = await api.get(`/api/search?q=${encodeURIComponent(q)}${mode === "contenuto" ? "&mode=content" : ""}`); }
  catch (e) { ctx.view.innerHTML = `<div class="page-head"><div><h1>${tr("Ricerca non riuscita")}</h1><p class="muted">${esc(e.message)}</p></div></div>`; return; }

  const head = h("div", { class: "search-head" });
  // cosa ho capito della richiesta
  if (r.understood.length) {
    head.append(h("div", { class: "chip-row tight" },
      h("span", { class: "muted small" }, tr("Ho capito:")),
      r.understood.map((f) => h("span", { class: "chip on", html: `${icon(FILTER_ICON[f.type] || "search", 14)} ${esc(f.label)}` })),
      r.text ? h("span", { class: "chip", html: `${icon("sparkle", 14)} “${esc(r.text)}”` }) : null,
      h("a", { class: "link small", href: `#/cerca/${encodeURIComponent(q)}/contenuto` }, tr("Cerca invece tutta la frase per contenuto"))));
  } else if (r.content_only) {
    head.append(h("p", { class: "muted small" }, tr("Ricerca solo per contenuto.") + " ", h("a", { class: "link", href: `#/cerca/${encodeURIComponent(q)}` }, tr("Torna alla ricerca normale"))));
  }
  // suggerimenti: persone e luoghi con quel nome
  const used = new Set(r.understood.map((f) => f.type + ":" + f.label));
  const sugg = h("div", { class: "chip-row" });
  for (const p of r.people) if (!used.has("person:" + p.name)) sugg.append(h("a", { class: "chip big", href: `#/persona/${p.id}`, html: `<img class="chip-avatar" src="/api/face/${p.cover_face_id}" alt=""><span>${esc(p.name)}</span><small>${fmt.num(p.count)}</small>` }));
  for (const p of r.places) if (!used.has(p.kind + ":" + p.name)) sugg.append(h("a", { class: "chip big", href: `#/luogo/${p.kind}/${encodeURIComponent(p.kind === "country" ? p.name : p.name + "|" + p.country)}`, html: `${icon("pin", 16)}<span>${esc(p.name)}</span><small>${fmt.num(p.count)}</small>` }));
  if (sugg.children.length) head.append(sugg);

  const tabs = r.tabs.map((t) => ({ ...t, items: t.grouped ? fromIds(t.ids).sort((a, b) => a - b) : fromIds(t.ids) })).filter((t) => t.items.length);
  if (!tabs.length) {
    const why = !r.smart ? tr("La ricerca per contenuto sarà disponibile dopo l'analisi delle foto.")
      : r.understood.length ? tr("Nessuna foto corrisponde a tutti i criteri insieme. Prova a toglierne uno.")
      : tr("Nessun risultato. Prova a descrivere la scena con altre parole, o cerca un luogo, una persona, un anno.");
    ctx.page({ title: `“${q}”`, subtitle: "", header: head, items: [], empty: why });
    return;
  }
  let current = tabs.find((t) => t.key === r.default) || tabs[0];
  const note = h("p", { class: "muted small search-note" });
  const seg = h("div", { class: "seg wrap" }, tabs.map((t) => h("button", { dataset: { key: t.key }, class: t === current ? "on" : "",
    html: `${t.poi || t.online ? icon("pin", 14) : t.key === "content" ? icon("sparkle", 14) : t.key === "text" ? icon("text", 14) : ""}<span>${esc(t.label)}</span>${t.key === "content" ? "" : `<small>${fmt.num(t.items.length)}</small>`}` })));
  const describe = () => {
    note.innerHTML = "";
    const inCity = current.city ? ", " + current.city + (current.district ? " – " + current.district : "") : "";
    const mapLink = () => h("a", { class: "link", href: `#/mappa/${current.lat.toFixed(5)},${current.lon.toFixed(5)},16` }, tr("Vedi sulla mappa"));
    if (current.poi && current.kind === "quartiere") note.append(tr("Foto scattate a {place}, in ordine di data.", { place: [current.city, current.district || current.label].filter(Boolean).join(" – ") }) + " ", mapLink());
    else if (current.poi) note.append(tr("Foto scattate vicino a {place}, in ordine di data.", { place: `${current.label} (${current.kind_label || current.kind})${inCity}` }) + " ", mapLink());
    else if (current.online) note.append(tr("Foto scattate in {place}, in ordine di data. Luogo trovato con OpenStreetMap.", { place: current.label + inCity }) + " ", mapLink());
    else if (current.key === "content") note.append(current.confidence < 0.05 && tabs.length === 1
      ? tr("Nessuna corrispondenza netta: queste sono le foto visivamente più vicine alla richiesta, dalla più pertinente.")
      : tr("Le foto il cui aspetto somiglia di più alla richiesta, dalla più pertinente: è una classifica, non un elenco di corrispondenze certe."));
    else if (current.key === "text") note.append(current.fuzzy?.length
      ? tr("Nessuna scritta identica: foto in cui compaiono parole quasi uguali ({words}), probabilmente lette male. In ordine di data.", { words: current.fuzzy.join(", ") })
      : tr("Foto in cui queste parole compaiono scritte (cartelli, targhe, biglietti, schermate), in ordine di data."));
    else if (current.key === "thing") note.append(tr("Foto riconosciute automaticamente come “{label}”, in ordine di data.", { label: current.label }) + " ", tabs.some((t) => t.key === "content") ? tr("Se ne manca qualcuna, guarda anche “Simili per contenuto”.") : "");
    else if (current.key === "names") note.append(tr("Foto il cui nome di file o cartella contiene il testo cercato."));
    else note.append(tr("Tutte le foto che rispettano i criteri, in ordine di data."));
  };
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    current = tabs.find((t) => t.key === b.dataset.key);
    for (const x of seg.children) x.classList.toggle("on", x === b);
    selection.clear();
    const g = ctx.grid;
    g.grouped = current.grouped;
    g.setItems(current.items);
    ctx.view.scrollTop = 0;
    describe();
  });
  const emptyThing = r.understood.find((f) => f.type === "thing" && f.empty);
  if (emptyThing) head.append(h("p", { class: "muted small" }, tr("Nessuna foto è stata riconosciuta con sicurezza come “{label}”: qui sotto le più simili.", { label: emptyThing.label })));
  if (tabs.length > 1) head.append(seg);
  head.append(note);
  describe();
  ctx.page({ title: `“${q}”`, subtitle: "", header: head, items: current.items, grouped: current.grouped });
}

export async function vicino(ctx, id) {
  let p;
  try { p = await api.get(`/api/pois/${id}`); } catch { return ctx.page({ title: tr("Luogo non trovato"), back: "#/luoghi", items: [] }); }
  const header = h("div", { class: "head-actions left" }, h("a", { class: "btn", href: `#/mappa/${p.lat.toFixed(5)},${p.lon.toFixed(5)},16`, html: `${icon("map", 16)} ${tr("Vedi sulla mappa")}` }));
  ctx.page({ title: p.name, subtitle: `${p.kind_label || p.kind} · ${tr("foto scattate nel raggio di {distance}", { distance: p.radius < 1 ? Math.round(p.radius * 1000) + " m" : p.radius.toLocaleString(locale) + " km" })}`, back: "#/luoghi", header, items: fromIds(p.ids).sort((a, b) => a - b) });
}

// ---------------------------------------------------------------- Esplora
export async function esplora(ctx) {
  ctx.view.innerHTML = "";
  const root = h("div", { class: "explore" });
  ctx.view.append(h("div", { class: "page-head" }, h("h1", {}, tr("Esplora"))), root);

  const { people } = await api.get("/api/people").catch(() => ({ people: [] }));
  if (people.length) {
    root.append(sectionHead(tr("Persone"), "#/persone", people.length > 10 ? tr("Tutte ({n})", { n: people.length }) : null),
      h("div", { class: "people-row" }, people.slice(0, 12).map(personCard)));
  }
  const cities = cityStats();
  if (cities.length) {
    root.append(sectionHead(tr("Luoghi"), "#/luoghi", tr("Tutti ({n})", { n: cities.length })),
      h("div", { class: "card-row" }, cities.slice(0, 10).map(placeCard)));
  }
  const { tags } = await api.get("/api/tags").catch(() => ({ tags: [] }));
  if (tags.length) {
    const top = tags.slice().sort((a, b) => b.count - a.count).slice(0, 14);
    root.append(sectionHead(tr("Cose"), "#/cose", tr("Tutte ({n})", { n: tags.length })), h("div", { class: "card-row" }, top.map(tagCard)));
  }
  const types = Object.entries(TYPES).map(([k, [label, fn]]) => ({ k, label, items: where(fn) })).filter((t) => t.items.length);
  root.append(sectionHead(tr("Tipi di contenuto"), null), h("div", { class: "card-row" }, types.map((t) =>
    h("a", { class: "card", href: `#/tipo/${t.k}`, html: `${cover(withThumb(t.items), "card-img")}<span class="card-label"><b>${t.label}</b><small>${fmt.num(t.items.length)}</small></span>` }))));
  const years = new Map();
  for (let i = 0; i < L.n; i++) { const y = fmt.year(L.t[i]); if (!years.has(y)) years.set(y, [i, 0]); const e = years.get(y); e[1]++; if (!L.th[e[0]] && L.th[i]) e[0] = i; }
  root.append(sectionHead(tr("Anni"), null), h("div", { class: "card-row" }, [...years].map(([y, [first, n]]) =>
    h("a", { class: "card", href: `#/anno/${y}`, html: `${cover(first, "card-img")}<span class="card-label"><b>${y}</b><small>${fmt.num(n)}</small></span>` }))));
}

const tagCard = (t) => h("a", { class: "card", href: `#/cosa/${t.key}`,
  html: `${cover(L.pos.get(t.cover), "card-img")}<span class="card-label"><b>${esc(t.label)}</b><small>${fmt.num(t.count)}</small></span>` });

// Tutte le categorie riconosciute, raggruppate come in Google Photos (tr("Cose"))
export async function cose(ctx) {
  const { tags } = await api.get("/api/tags");
  ctx.view.innerHTML = "";
  ctx.view.append(h("div", { class: "page-head" }, h("div", {}, h("a", { class: "back", href: "#/esplora", html: icon("back", 20) }), h("h1", {}, tr("Cose")),
    h("p", { class: "muted" }, `${fmt.plural(tags.length, "categoria riconosciuta nelle tue foto.", "categorie riconosciute nelle tue foto.")} ${tr("Puoi cercarle per nome, anche insieme a un luogo o a un anno (“pizza roma 2025”).")}`))));
  if (!tags.length) { ctx.view.append(h("p", { class: "empty" }, tr("Le categorie compaiono al termine dell'analisi delle foto."))); return; }
  const groups = new Map();
  for (const t of tags) { if (!groups.has(t.group)) groups.set(t.group, []); groups.get(t.group).push(t); }
  for (const [g, list] of groups) {
    ctx.view.append(h("div", { class: "section-head" }, h("h2", { class: "section-title" }, g)),
      h("div", { class: "card-grid" }, list.sort((a, b) => b.count - a.count).map(tagCard)));
  }
}

export async function cosa(ctx, key) {
  let t;
  try { t = await api.get(`/api/tags/${key}`); } catch { return ctx.page({ title: tr("Categoria non trovata"), back: "#/cose", items: [] }); }
  ctx.page({ title: t.label, subtitle: `${t.group} · ${fmt.plural(t.ids.length, "elemento riconosciuto automaticamente", "elementi riconosciuti automaticamente")}`, back: "#/cose", items: fromIds(t.ids).sort((a, b) => a - b),
    empty: tr("Nessuna foto riconosciuta in questa categoria.") });
}

export const anno = (ctx, y) => ctx.page({ title: String(y), back: "#/esplora", items: where((i) => fmt.year(L.t[i]) === +y) });

const sectionHead = (title, href, more) => h("div", { class: "section-head" }, h("h2", { class: "section-title" }, title), href && more ? h("a", { class: "link", href }, more) : null);

function personCard(p) {
  return h("a", { class: "person", href: `#/persona/${p.id}`, dataset: { id: p.id },
    html: `<img src="/api/face/${p.cover_face_id}" alt=""><b>${p.name ? esc(p.name) : `<span class="muted">${tr("Aggiungi nome")}</span>`}</b><small>${fmt.plural(p.count, "foto", "foto")}</small>` });
}

// ---------------------------------------------------------------- Persone
export async function persone(ctx) {
  const state = { merge: false, picked: new Set(), hidden: false };
  async function draw() {
    const { people } = await api.get(`/api/people?hidden=${state.hidden ? 1 : 0}`);
    ctx.view.innerHTML = "";
    const tools = h("div", { class: "head-actions" },
      state.merge
        ? [h("span", { class: "muted" }, fmt.plural(state.picked.size, "selezionata", "selezionate")),
           h("button", { class: "btn primary", disabled: state.picked.size < 2, onclick: doMerge }, tr("Unisci")),
           h("button", { class: "btn", onclick: () => { state.merge = false; state.picked.clear(); draw(); } }, tr("Annulla"))]
        : [h("button", { class: "btn", onclick: () => { state.merge = true; draw(); }, html: `${icon("merge", 16)} ${tr("Unisci persone")}` }),
           h("button", { class: "btn", onclick: () => { state.hidden = !state.hidden; draw(); } }, state.hidden ? tr("Nascondi le nascoste") : tr("Mostra anche le nascoste"))]);
    ctx.view.append(h("div", { class: "page-head" }, h("div", {}, h("h1", {}, tr("Persone")),
      h("p", { class: "muted" }, state.merge ? tr("Scegli i gruppi che sono la stessa persona: confluiscono nel primo che selezioni.") : `${fmt.plural(people.length, "persona riconosciuta automaticamente.", "persone riconosciute automaticamente.")} ${tr("Clicca per dare un nome.")}`)), tools));
    if (!people.length) { ctx.view.append(h("p", { class: "empty" }, tr("Ancora nessun volto raggruppato: compaiono al termine dell'indicizzazione."))); return; }
    const grid = h("div", { class: "people-grid" + (state.merge ? " merging" : "") }, people.map((p) => {
      const c = personCard(p);
      if (p.hidden) c.classList.add("dim");
      if (state.picked.has(p.id)) c.classList.add("picked");
      if (state.merge) c.addEventListener("click", (e) => {
        e.preventDefault();
        state.picked.has(p.id) ? state.picked.delete(p.id) : state.picked.add(p.id);
        c.classList.toggle("picked");
        $(".head-actions .muted", ctx.view).textContent = fmt.plural(state.picked.size, "selezionata", "selezionate");
        $(".head-actions .btn.primary", ctx.view).disabled = state.picked.size < 2;
      });
      return c;
    }));
    ctx.view.append(grid);
  }
  async function doMerge() {
    const [target, ...sources] = [...state.picked];
    await api.post("/api/people/merge", { target, sources });
    toast(tr("Persone unite"));
    state.merge = false; state.picked.clear();
    draw();
  }
  await draw();
}

export async function persona(ctx, id) {
  let p;
  try { p = await api.get(`/api/people/${id}`); } catch { return ctx.page({ title: tr("Persona non trovata"), back: "#/persone", items: [] }); }
  const name = h("input", { class: "title-input", value: p.name || "", placeholder: tr("Aggiungi un nome"), "aria-label": tr("Nome") });
  const save = async () => {
    const v = name.value.trim();
    if (v === (p.name || "")) return;
    const r = await api.post(`/api/people/${id}`, { name: v });
    p.name = v;
    if (r.merged_into) { toast(tr("Unita a “{name}”", { name: v })); location.hash = `#/persona/${r.merged_into}`; } else toast(v ? tr("Nome salvato") : tr("Nome rimosso"));
  };
  name.addEventListener("change", save);
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") name.blur(); });
  const avatar = h("img", { class: "person-avatar", src: `/api/face/${p.cover_face_id}`, alt: "" });
  const facesBox = h("div", { class: "face-wall", hidden: true });
  const seg = h("div", { class: "seg" },
    h("button", { class: "on", dataset: { v: "foto" } }, tr("Foto")),
    h("button", { dataset: { v: "volti" } }, `${tr("Volti")} · ${fmt.num(p.faces.length)}`));
  const header = h("div", {},
    h("div", { class: "person-head" }, h("a", { class: "back", href: "#/persone", "aria-label": tr("Indietro"), html: icon("back", 20) }), avatar,
      h("div", {}, name, h("p", { class: "muted" }, fmt.plural(p.ids.length, "foto", "foto"))),
      h("div", { class: "head-actions" },
        p.ids.length > 1 ? h("button", { class: "btn", title: tr("Seleziona tutte le foto (⌘A)"), html: `${icon("check", 16)}<span>${tr("Seleziona tutto")}</span>`, onclick: () => ctx.selectAll() }) : null,
        h("button", { class: "btn", onclick: async () => { await api.post(`/api/people/${id}`, { hidden: !p.hidden }); toast(p.hidden ? tr("Persona di nuovo visibile") : tr("Persona nascosta dall'elenco")); location.hash = "#/persone"; } }, p.hidden ? tr("Mostra nell'elenco") : tr("Nascondi dall'elenco")))),
    seg, facesBox);
  const items = fromIds(p.ids);
  // Vista tr("Volti"): ogni volto ritagliato, per togliere quelli sbagliati e scegliere la copertina
  const renderFaces = () => {
    facesBox.innerHTML = "";
    facesBox.append(h("p", { class: "muted small" }, tr("Passa sopra un volto: la stella lo usa come copertina, la × lo toglie da questa persona (la foto resta). Clic sul volto per aprire la foto.")));
    const wall = h("div", { class: "face-grid" });
    for (const f of p.faces) {
      wall.append(h("div", { class: "face-tile" + (f.id === p.cover_face_id ? " cover" : ""), dataset: { face: f.id } },
        h("button", { class: "face-open", title: tr("Apri la foto"), "aria-label": tr("Apri la foto") }, h("img", { src: `/api/face/${f.id}`, alt: "", loading: "lazy" })),
        h("div", { class: "face-actions" },
          h("button", { class: "icon-btn", title: tr("Usa come copertina"), "aria-label": tr("Usa come copertina"), dataset: { act: "cover" }, html: icon("star", 15) }),
          h("button", { class: "icon-btn", title: tr("Non è questa persona"), "aria-label": tr("Non è questa persona"), dataset: { act: "drop" }, html: icon("x", 15) }))));
    }
    facesBox.append(wall);
  };
  facesBox.addEventListener("click", async (e) => {
    const tile = e.target.closest(".face-tile");
    if (!tile) return;
    const fid = +tile.dataset.face, f = p.faces.find((x) => x.id === fid), act = e.target.closest("[data-act]")?.dataset.act;
    try {
      if (act === "cover") {
        await api.post(`/api/people/${id}`, { cover_face_id: fid });
        p.cover_face_id = fid;
        avatar.src = `/api/face/${fid}`;
        $$(".face-tile.cover", facesBox).forEach((t) => t.classList.toggle("cover", false));
        tile.classList.add("cover");
        toast(tr("Copertina aggiornata"));
      } else if (act === "drop") {
        await api.post(`/api/faces/${fid}`, { person_id: null });
        p.faces = p.faces.filter((x) => x.id !== fid);
        tile.classList.add("leaving");
        setTimeout(() => tile.parentNode?.removeChild(tile), 260);
        seg.children[1].textContent = `${tr("Volti")} · ${fmt.num(p.faces.length)}`;
        toast(tr("Volto tolto da questa persona"));
      } else if (e.target.closest(".face-open")) {
        const pos = items.indexOf(L.pos.get(f.asset_id));
        if (pos >= 0) openViewer(items, pos);
      }
    } catch (err) { toast(err.message); }
  });
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    for (const x of seg.children) x.classList.toggle("on", x === b);
    const faces = b.dataset.v === "volti";
    facesBox.hidden = !faces;
    if (faces && !facesBox.children.length) renderFaces();
    if (ctx.grid) { ctx.grid.el.hidden = faces; ctx.grid.scrubber && (ctx.grid.scrubber.hidden = faces); }
  });
  ctx.page({ title: null, header, items, name: p.name || tr("Foto") });
  if (!p.name) name.focus();
}

// ---------------------------------------------------------------- Luoghi
function cityStats() {
  const m = new Map();
  for (let i = 0; i < L.n; i++) {
    const p = L.p[i];
    if (p < 0) continue;
    const e = m.get(p) || { place: L.places[p], count: 0, first: i };
    e.count++;
    if (!L.th[e.first] && L.th[i]) e.first = i;
    m.set(p, e);
  }
  // unisce le voci con stessa città+paese (regioni scritte diversamente)
  const merged = new Map();
  for (const e of m.values()) {
    const key = e.place[0] + "|" + e.place[2];
    const x = merged.get(key);
    if (x) { x.count += e.count; if (!L.th[x.first] || (L.th[e.first] && e.first < x.first)) x.first = e.first; } else merged.set(key, { ...e });
  }
  return [...merged.values()].sort((a, b) => b.count - a.count);
}

const placeCard = (c) => h("a", { class: "card", href: `#/luogo/city/${encodeURIComponent(c.place[0] + "|" + c.place[2])}`,
  html: `${cover(c.first, "card-img")}<span class="card-label"><b>${esc(c.place[0])}</b><small>${fmt.num(c.count)} · ${esc(c.place[2])}</small></span>` });

export function luoghi(ctx) {
  ctx.view.innerHTML = "";
  const cities = cityStats();
  ctx.view.append(h("div", { class: "page-head" }, h("div", {}, h("h1", {}, tr("Luoghi")),
    h("p", { class: "muted" }, `${fmt.plural(cities.length, "località", "località")} · ${fmt.plural(where((i) => L.lat[i] != null).length, "foto con posizione", "foto con posizione")}`)),
    h("div", { class: "head-actions" }, h("a", { class: "btn", href: "#/mappa", html: `${icon("map", 16)} ${tr("Apri la mappa")}` }))));
  if (!cities.length) { ctx.view.append(h("p", { class: "empty" }, tr("Nessuna foto con posizione GPS."))); return; }
  const poiBox = h("div", {});
  ctx.view.append(poiBox);
  api.get("/api/pois").then(({ pois }) => {
    if (!pois.length || !poiBox.isConnected) return;
    const FEW = 18;
    const chip = (p) => h("a", { class: "chip big", href: `#/vicino/${p.id}`, title: p.kind_label || p.kind, html: `${icon("pin", 14)}<span>${esc(p.name)}</span><small>${fmt.num(p.count)}</small>` });
    const row = h("div", { class: "chip-row" }, pois.slice(0, FEW).map(chip));
    const more = pois.length > FEW ? h("button", { class: "link small as-link", onclick: () => { row.append(...pois.slice(FEW).map(chip)); more.remove(); } }, tr("Mostra tutti ({n})", { n: fmt.num(pois.length) })) : null;
    poiBox.append(
      h("div", { class: "section-head" }, h("h2", { class: "section-title" }, tr("Punti d'interesse")), h("span", { class: "muted small" }, tr("monumenti, piazze, stazioni, parchi vicino a cui hai scattato"))),
      row, more);
  }).catch(() => {});
  const byCountry = new Map();
  for (const c of cities) { if (!byCountry.has(c.place[2])) byCountry.set(c.place[2], []); byCountry.get(c.place[2]).push(c); }
  const countries = [...byCountry].sort((a, b) => b[1].reduce((s, c) => s + c.count, 0) - a[1].reduce((s, c) => s + c.count, 0));
  for (const [country, list] of countries) {
    const total = list.reduce((s, c) => s + c.count, 0);
    ctx.view.append(h("div", { class: "section-head" }, h("h2", { class: "section-title" }, country),
      h("a", { class: "link", href: `#/luogo/country/${encodeURIComponent(country)}` }, tr("Tutte le {n} foto", { n: fmt.num(total) }))),
      h("div", { class: "card-grid" }, list.map(placeCard)));
  }
}

export function luogo(ctx, kind, raw) {
  const v = decodeURIComponent(raw);
  let items, title, sub = "";
  if (kind === "country") { items = where((i) => placeOf(i)?.[2] === v); title = v; }
  else if (kind === "admin") { const [a, c] = v.split("|"); items = where((i) => { const p = placeOf(i); return p && p[1] === a && (!c || p[2] === c); }); title = a; sub = c || ""; }
  else { const [city, c] = v.split("|"); items = where((i) => { const p = placeOf(i); return p && p[0] === city && (!c || p[2] === c); }); title = city; sub = c || ""; }
  const pts = items.filter((i) => L.lat[i] != null);
  const header = h("div", { class: "head-actions left" });
  if (pts.length) {
    const lat = pts.reduce((s, i) => s + L.lat[i], 0) / pts.length, lon = pts.reduce((s, i) => s + L.lon[i], 0) / pts.length;
    header.append(h("a", { class: "btn", href: `#/mappa/${lat.toFixed(4)},${lon.toFixed(4)},${kind === "country" ? 6 : 12}`, html: `${icon("map", 16)} ${tr("Vedi sulla mappa")}` }));
  }
  ctx.page({ title, subtitle: sub, back: "#/luoghi", header, items });
}

// ---------------------------------------------------------------- Mappa
// Mappa: gruppi di miniature; un clic su un gruppo avvicina la mappa finché le foto si separano,
// poi (foto nello stesso punto, o mappa già vicinissima) le elenca nel pannello laterale.
export function mappa(ctx, at, selId) {
  const Lf = window.L;
  ctx.view.innerHTML = "";
  ctx.view.classList.add("map-view");
  const pts = where((i) => L.lat[i] != null);
  if (!pts.length) {
    ctx.view.append(h("p", { class: "empty" }, tr("Nessuna foto con posizione GPS.")));
    return () => ctx.view.classList.remove("map-view");
  }
  const el = h("div", { id: "map" });
  const areaBtn = h("button", { class: "btn primary map-area" }, tr("Foto in quest'area"));
  const seg = h("div", { class: "seg" },
    h("button", { class: "on", dataset: { mode: "foto" } }, tr("Foto")),
    h("button", { dataset: { mode: "heat" } }, tr("Heatmap")));
  const bar = h("div", { class: "map-bar" }, seg, areaBtn);
  const sheet = h("aside", { class: "map-sheet", hidden: true, "aria-label": tr("Foto scelte sulla mappa") });
  ctx.view.append(el, bar, sheet);

  let saved = null;
  try { saved = JSON.parse(sessionStorage.getItem("lollos-map") || "null"); } catch {}
  const MAXZ = 19;
  const map = Lf.map(el, { zoomControl: false, worldCopyJump: true, maxZoom: MAXZ });
  Lf.control.zoom({ position: "bottomright", zoomInTitle: tr("Avvicina"), zoomOutTitle: tr("Allontana") }).addTo(map);
  baseTiles({ maxZoom: MAXZ, attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>' }).addTo(map);
  if (at) { const [la, lo, z] = at.split(",").map(Number); map.setView([la, lo], Math.min(MAXZ, z || 13)); }
  else if (saved) map.setView(saved.c, saved.z);
  else map.fitBounds(Lf.latLngBounds(pts.map((i) => [L.lat[i], L.lon[i]])), { padding: [40, 40] });

  const badge = (n) => (n > 999 ? (Math.round(n / 100) / 10).toLocaleString(locale) + "k" : String(n));
  const cluster = Lf.markerClusterGroup({
    chunkedLoading: true, showCoverageOnHover: false, maxClusterRadius: 64,
    spiderfyOnMaxZoom: false, zoomToBoundsOnClick: false, // niente "ragnatela" di centinaia di miniature
    iconCreateFunction: (c) => {
      const kids = c.getAllChildMarkers(), n = c.getChildCount();
      const i = (kids.find((k) => L.th[k.options.idx]) || kids[0]).options.idx;
      return Lf.divIcon({ className: "", iconSize: [58, 58], html: `<div class="map-pin many">${L.th[i] ? `<img src="/api/thumb/${L.id[i]}" alt="">` : ""}<span>${badge(n)}</span></div>` });
    },
  });
  cluster.addLayers(pts.map((i) => Lf.marker([L.lat[i], L.lon[i]], {
    idx: i, icon: Lf.divIcon({ className: "", iconSize: [46, 46], html: `<div class="map-pin">${L.th[i] ? `<img src="/api/thumb/${L.id[i]}" alt="">` : ""}</div>` }),
  })));
  cluster.on("click", (e) => selectPhoto(e.layer.options.idx)); // clic su una foto: la seleziono (scheda a lato)
  cluster.on("clusterclick", (e) => {
    const c = e.layer, b = c.getBounds();
    const spread = map.distance(b.getSouthWest(), b.getNorthEast());
    const target = Math.min(map.getBoundsZoom(b, false, Lf.point(120, 120)), MAXZ - 1);
    // si avvicina solo se serve davvero a separare le foto; altrimenti le mostra
    if (spread > 25 && target > map.getZoom()) map.flyToBounds(b, { padding: [60, 60], maxZoom: MAXZ - 1, duration: 0.6 });
    else openSheet(c.getAllChildMarkers().map((m) => m.options.idx));
  });
  const heat = Lf.heatLayer(pts.map((i) => [L.lat[i], L.lon[i], 0.6]), { radius: 20, blur: 24, maxZoom: 11, minOpacity: 0.35 });
  map.addLayer(cluster);

  // ---- pannello con le foto scelte (gruppo cliccato o area visibile)
  let sheetGrid = null;
  const span = (items) => {
    const a = L.t[items[items.length - 1]], b = L.t[items[0]];
    if (!a || !b) return "";
    if (fmt.day(a) === fmt.day(b)) return fmt.day(a);
    return b - a > 86400 * 45 ? `${fmt.month(a)} – ${fmt.month(b)}` : `${fmt.day(a)} – ${fmt.day(b)}`;
  };
  function openSheet(idx, title) {
    const items = idx.slice().sort((a, b) => a - b);
    clearSelection();
    sheetGrid?.destroy();
    sheetGrid = null;
    const place = topPlaces(items, 1)[0];
    const body = h("div", { class: "ms-body" });
    sheet.replaceChildren(
      h("div", { class: "ms-head" },
        h("div", { class: "ms-title" }, h("b", {}, title || place || tr("Foto")),
          h("small", {}, [fmt.plural(items.length, "elemento", "elementi"), title && place ? place : null, span(items)].filter(Boolean).join(" · "))),
        h("button", { class: "icon-btn", "aria-label": tr("Chiudi"), title: tr("Chiudi (Esc)"), html: icon("x", 20), onclick: closeSheet })),
      body);
    sheet.hidden = false;
    ctx.view.classList.add("sheet-open");
    sheet.classList.remove("in"); void sheet.offsetWidth; sheet.classList.add("in");
    sheetGrid = new Grid(body, body, { items, grouped: true, scrubber: false,
      onOpen: (pos) => openViewer(sheetGrid.items, pos, { onChange: () => sheetGrid?.refreshTiles(), locate: (i) => sheetGrid?.revealItem(i) }) });
  }
  function closeSheet() {
    sheetGrid?.destroy();
    sheetGrid = null;
    sheet.hidden = true;
    sheet.replaceChildren();
    ctx.view.classList.remove("sheet-open");
    if (selected != null) { clearSelection(); syncUrl(); }
  }

  // ---- foto selezionata: segnaposto evidenziato sopra i gruppi + scheda con la foto e quelle scattate lì vicino.
  // Si arriva così dalla minimappa del visualizzatore; un clic su un'altra foto cambia la selezione.
  let selected = null, selMarker = null;
  const NEAR_M = 60;
  function clearSelection() { selMarker?.remove(); selMarker = null; selected = null; }
  function syncUrl() {
    const c = selected != null ? [L.lat[selected], L.lon[selected]] : [map.getCenter().lat, map.getCenter().lng];
    const hash = `#/mappa/${c[0].toFixed(5)},${c[1].toFixed(5)},${map.getZoom()}${selected != null ? "/" + L.id[selected] : ""}`;
    if (location.hash !== hash) history.replaceState(history.state, "", hash); // aggiorna l'indirizzo senza ricaricare la pagina
  }
  // la foto scelta non deve finire sotto la scheda: sposto la mappa quel tanto che basta
  function keepVisible(i, center) {
    const narrow = innerWidth < 860, sw = narrow ? 0 : sheet.offsetWidth + 24, sh = narrow ? sheet.offsetHeight : 0;
    const size = map.getSize(), p = map.latLngToContainerPoint([L.lat[i], L.lon[i]]);
    const cx = (size.x - sw) / 2, cy = (size.y - sh) / 2;
    if (center || p.x > size.x - sw - 40 || p.x < 40 || p.y > size.y - sh - 40 || p.y < 70) map.panBy([p.x - cx, p.y - cy], { animate: !center });
  }
  function selectPhoto(i, center = false) {
    if (L.lat[i] == null) return;
    sheetGrid?.destroy();
    sheetGrid = null;
    clearSelection();
    selected = i;
    selMarker = Lf.marker([L.lat[i], L.lon[i]], { zIndexOffset: 100000, keyboard: false, title: tr("Foto selezionata"),
      icon: Lf.divIcon({ className: "", iconSize: [66, 66], html: `<div class="map-pin sel">${L.th[i] ? `<img src="/api/thumb/${L.id[i]}" alt="">` : ""}</div>` }) }).addTo(map);
    const here = Lf.latLng(L.lat[i], L.lon[i]);
    const near = pts.filter((j) => j !== i && here.distanceTo([L.lat[j], L.lon[j]]) <= NEAR_M).sort((a, b) => a - b);
    const items = [i, ...near];
    const place = topPlaces([i], 1)[0];
    const photoImg = h("img", { src: `/api/preview/${L.id[i]}`, alt: "", onerror: function () { if (L.th[i]) this.src = `/api/thumb/${L.id[i]}`; } });
    const open = () => openViewer(items, 0, { locate: (j) => (j === i ? photoImg : sheetGrid?.revealItem(j)) });
    const dayHash = dayHashOf(i);
    const body = h("div", { class: "ms-body" },
      h("button", { class: "ms-photo", title: tr("Apri la foto"), onclick: open }, photoImg,
        L.k[i] === 1 ? h("span", { class: "badge", html: `${icon("play", 10, true)} ${L.d[i] ? fmt.dur(L.d[i]) : ""}` }) : null),
      h("div", { class: "ms-meta" },
        h("b", {}, L.t[i] ? fmt.full(L.t[i]) : tr("Data sconosciuta")),
        h("small", {}, [L.t[i] ? fmt.time(L.t[i]) : null, place].filter(Boolean).join(" · "))),
      h("div", { class: "ms-actions" },
        h("button", { class: "btn primary", html: `${icon("photo", 16)} ${tr("Apri la foto")}`, onclick: open }),
        h("a", { class: "btn", href: dayHash, html: `${icon("calendar", 16)} ${tr("Vai al giorno")}` })),
      near.length ? h("h3", {}, `${tr("Scattate qui vicino")} · ${fmt.num(near.length)}`) : h("p", { class: "muted small" }, tr("Nessun'altra foto scattata qui vicino.")));
    sheet.replaceChildren(
      h("div", { class: "ms-head" },
        h("div", { class: "ms-title" }, h("b", {}, tr("Foto selezionata")), h("small", {}, place || tr("Posizione della foto"))),
        h("button", { class: "icon-btn", "aria-label": tr("Chiudi"), title: tr("Chiudi (Esc)"), html: icon("x", 20), onclick: closeSheet })),
      body);
    sheet.hidden = false;
    ctx.view.classList.add("sheet-open");
    sheet.classList.remove("in"); void sheet.offsetWidth; sheet.classList.add("in");
    if (near.length) {
      sheetGrid = new Grid(body, body, { items: near, grouped: true, scrubber: false,
        onOpen: (pos) => openViewer(sheetGrid.items, pos, { onChange: () => sheetGrid?.refreshTiles(), locate: (j) => sheetGrid?.revealItem(j) }) });
    }
    keepVisible(i, center);
    syncUrl();
  }
  const onKey = (e) => { if (e.key === "Escape" && !sheet.hidden && !viewerOpen() && !$("#dialog-root").children.length) { e.stopPropagation(); closeSheet(); } };
  document.addEventListener("keydown", onKey, true);

  const visible = () => { const b = map.getBounds(); return pts.filter((i) => b.contains([L.lat[i], L.lon[i]])); };
  seg.addEventListener("click", (e) => {
    const m = e.target.closest("[data-mode]")?.dataset.mode;
    if (!m) return;
    for (const b of seg.children) b.classList.toggle("on", b.dataset.mode === m);
    if (m === "heat") { map.removeLayer(cluster); map.addLayer(heat); } else { map.removeLayer(heat); map.addLayer(cluster); }
  });
  areaBtn.addEventListener("click", () => { const v = visible(); if (v.length) openSheet(v, tr("In quest'area")); });
  const count = () => {
    const n = visible().length;
    areaBtn.innerHTML = n ? `<span class="wide-only">${tr("Mostra")}</span><span class="narrow-only">${tr("Vedi")}</span> ${fmt.plural(n, "foto", "foto")}<span class="wide-only"> ${tr("in quest'area")}</span>` : tr("Nessuna foto qui");
    areaBtn.disabled = !n;
    try { sessionStorage.setItem("lollos-map", JSON.stringify({ c: [map.getCenter().lat, map.getCenter().lng], z: map.getZoom() })); } catch {}
  };
  map.on("moveend", () => { count(); if (selected != null) syncUrl(); }); count();
  // la mappa nasce durante l'animazione d'ingresso della pagina: ricalcolo le dimensioni quando è ferma
  const ro = new ResizeObserver(() => map.invalidateSize());
  ro.observe(el);
  setTimeout(() => map.invalidateSize(), 350);
  // arrivo dalla minimappa di una foto: quella foto è selezionata e al centro
  const selIdx = selId != null ? L.pos.get(+selId) : undefined;
  if (selIdx !== undefined && L.lat[selIdx] != null) {
    map.setView([L.lat[selIdx], L.lon[selIdx]], Math.max(17, Math.min(MAXZ - 1, map.getZoom())), { animate: false });
    selectPhoto(selIdx, true);
    setTimeout(() => { map.invalidateSize(); if (selected === selIdx) keepVisible(selIdx, true); }, 380);
  }
  return () => {
    document.removeEventListener("keydown", onKey, true);
    ro.disconnect();
    closeSheet();
    map.remove();
    ctx.view.classList.remove("map-view", "sheet-open");
  };
}

// ---------------------------------------------------------------- Cartelle
export function cartelle(ctx, raw, focus) {
  const path = raw ? decodeURIComponent(raw) : "";
  const prefix = path ? path + "/" : "";
  const subs = new Map(); // nome sottocartella -> {count, first}
  const here = [];
  for (let i = 0; i < L.n; i++) {
    const f = L.folders[L.fo[i]];
    if (f === path) here.push(i);
    else if (f.startsWith(prefix) || !path) {
      const rest = path ? f.slice(prefix.length) : f;
      if (path && !f.startsWith(prefix)) continue;
      const name = rest.split("/")[0];
      const e = subs.get(name) || { count: 0, first: i };
      e.count++;
      if (!L.th[e.first] && L.th[i]) e.first = i;
      subs.set(name, e);
    }
  }
  const crumbs = h("nav", { class: "crumbs" }, h("a", { href: "#/cartelle" }, tr("Foto")));
  let acc = "";
  for (const part of path ? path.split("/") : []) { acc += (acc ? "/" : "") + part; crumbs.append(" / ", h("a", { href: `#/cartella/${encodeURIComponent(acc)}` }, part)); }
  const header = h("div", {}, crumbs);
  if (subs.size) {
    header.append(h("div", { class: "card-grid folders" }, [...subs].sort((a, b) => a[0].localeCompare(b[0], locale, { numeric: true })).map(([name, e]) =>
      h("a", { class: "card", href: `#/cartella/${encodeURIComponent(prefix + name)}`, html: `${cover(e.first, "card-img")}<span class="card-label"><b>${icon("folder", 14)} ${esc(name)}</b><small>${fmt.num(e.count)}</small></span>` }))));
  }
  ctx.page({ title: path ? path.split("/").pop() : tr("Cartelle"), subtitle: path ? "" : tr("La struttura delle cartelle così com'è sul disco"), header, items: here, empty: subs.size ? "" : tr("Cartella vuota."), focus });
}
export const cartella = cartelle;

// ---------------------------------------------------------------- Album
export async function album(ctx, id) {
  if (!id) {
    const { albums } = await api.get("/api/albums");
    ctx.view.innerHTML = "";
    ctx.view.append(h("div", { class: "page-head" }, h("div", {}, h("h1", {}, tr("Album")), h("p", { class: "muted" }, tr("Raccolte tue: non spostano né copiano i file sul disco."))),
      h("div", { class: "head-actions" }, h("button", { class: "btn primary", html: `${icon("plus", 16)} ${tr("Nuovo album")}`, onclick: async () => {
        const name = await prompt(tr("Nuovo album"), { placeholder: tr("Es. Interrail 2026"), confirm: tr("Crea") });
        if (name) { const r = await api.post("/api/albums", { name }); location.hash = `#/album/${r.id}`; }
      } }))));
    if (!albums.length) { ctx.view.append(h("p", { class: "empty" }, tr("Nessun album. Seleziona delle foto e scegli “Aggiungi ad album”."))); return; }
    ctx.view.append(h("div", { class: "card-grid" }, albums.map((a) => h("a", { class: "card", href: `#/album/${a.id}`,
      html: `${cover(L.pos.get(a.cover), "card-img")}<span class="card-label"><b>${esc(a.name)}</b><small>${fmt.plural(a.count, "elemento", "elementi")}</small></span>` }))));
    return;
  }
  let a;
  try { a = await api.get(`/api/albums/${id}`); } catch { return ctx.page({ title: tr("Album non trovato"), back: "#/album", items: [] }); }
  const header = h("div", { class: "head-actions left" },
    h("button", { class: "btn", onclick: async () => { const n = await prompt(tr("Rinomina album"), { value: a.name }); if (n) { await api.post(`/api/albums/${id}`, { name: n }); ctx.reload(); } } }, tr("Rinomina")),
    h("button", { class: "btn danger", onclick: async () => {
      const ok = await dialog({ title: tr("Eliminare l'album “{name}”?", { name: a.name }), body: tr("Le foto restano in libreria e sul disco: sparisce solo la raccolta."), actions: [{ label: tr("Annulla"), value: null }, { label: tr("Elimina album"), value: true, danger: true }] });
      if (ok) { await api.del(`/api/albums/${id}`); location.hash = "#/album"; }
    } }, tr("Elimina album")));
  ctx.page({ title: a.name, back: "#/album", header, items: fromIds(a.ids).sort((x, y) => x - y), albumId: +id, empty: tr("Album vuoto. Seleziona delle foto e scegli “Aggiungi ad album”.") });
}

export async function addToAlbumDialog(ids) {
  const { albums } = await api.get("/api/albums");
  const list = h("div", { class: "pick-list" }, albums.map((a) => h("button", { class: "pick", dataset: { id: a.id } }, h("b", {}, a.name), h("small", {}, fmt.plural(a.count, "elemento", "elementi")))));
  const input = h("input", { class: "input", placeholder: tr("Oppure crea un nuovo album…") });
  let chosen = null;
  list.addEventListener("click", (e) => { const b = e.target.closest(".pick"); if (!b) return; chosen = +b.dataset.id; $$(".pick", list).forEach((x) => x.classList.toggle("on", x === b)); input.value = ""; });
  input.addEventListener("input", () => { chosen = null; $$(".pick", list).forEach((x) => x.classList.remove("on")); });
  const ok = await dialog({ title: tr("Aggiungi {items} a un album", { items: fmt.plural(ids.length, "elemento", "elementi") }), body: h("div", {}, albums.length ? list : null, input),
    actions: [{ label: tr("Annulla"), value: null }, { label: tr("Aggiungi"), value: () => ({ chosen, name: input.value.trim() }), primary: true }] });
  if (!ok || (!ok.chosen && !ok.name)) return false;
  if (ok.chosen) await api.post(`/api/albums/${ok.chosen}`, { add: ids });
  else await api.post("/api/albums", { name: ok.name, ids });
  toast(tr("Aggiunte all'album"));
  return true;
}

// ---------------------------------------------------------------- Duplicati
export async function duplicati(ctx) {
  ctx.view.innerHTML = `<div class="page-head"><h1>${tr("Duplicati")}</h1></div><div class="loading-bar"></div>`;
  const d = await api.get("/api/duplicates");
  ctx.view.innerHTML = "";
  ctx.view.append(h("div", { class: "page-head" }, h("div", {}, h("h1", {}, tr("Duplicati")),
    h("p", { class: "muted" }, tr("Qui puoi solo nascondere le copie dalla libreria: l'app non cancella né sposta mai i file sul disco. Per liberare spazio, i percorsi qui sotto ti dicono cosa eliminare a mano dal Finder.")))));
  const block = (title, sub, groups) => {
    if (!groups.length) return;
    ctx.view.append(h("div", { class: "section-head" }, h("h2", { class: "section-title" }, `${title} (${groups.length})`), h("span", { class: "muted" }, sub)));
    const wrap = h("div", { class: "dup-list" });
    for (const g of groups.slice(0, 200)) {
      wrap.append(h("div", { class: "dup-group" }, g.map((a, n) => h("div", { class: "dup-item" },
        h("img", { src: `/api/thumb/${a.id}`, loading: "lazy", alt: "", onclick: () => ctx.open(fromIds(g.map((x) => x.id)), Math.max(0, fromIds(g.map((x) => x.id)).indexOf(L.pos.get(a.id)))) }),
        h("div", { class: "dup-meta" }, h("b", {}, a.path.split("/").pop()), h("small", {}, a.path.split("/").slice(0, -1).join("/")), h("small", {}, `${fmt.bytes(a.size)}${a.width ? ` · ${a.width}×${a.height}` : ""}`)),
        n > 0 ? h("button", { class: "btn small", onclick: async (e) => { await api.post("/api/assets/hide", { ids: [a.id], value: 1 }); e.target.closest(".dup-item").classList.add("dim"); e.target.replaceWith(h("small", { class: "muted" }, tr("Nascosta"))); ctx.libraryChanged(); } }, tr("Nascondi")) : h("small", { class: "muted" }, tr("Tenuta"))))));
    }
    ctx.view.append(wrap);
  };
  block(tr("Copie identiche"), d.wasted ? tr("{size} occupati dalle copie", { size: fmt.bytes(d.wasted) }) : "", d.exact);
  block(tr("Scatti quasi identici"), tr("stessa scena a pochi secondi di distanza"), d.near);
  if (!d.exact.length && !d.near.length) ctx.view.append(h("p", { class: "empty" }, tr("Nessun duplicato trovato (l'analisi si completa con l'indicizzazione).")));
}

// ---------------------------------------------------------------- Nascoste
export async function nascoste(ctx) {
  const d = await api.get("/api/library?hidden=1");
  ctx.view.innerHTML = "";
  ctx.view.append(h("div", { class: "page-head" }, h("div", {}, h("a", { class: "back", href: "#/impostazioni", html: icon("back", 20) }), h("h1", {}, tr("Elementi nascosti")),
    h("p", { class: "muted" }, tr("Nascosti solo dalla libreria: i file sono sempre al loro posto sul disco.")))));
  if (!d.id.length) { ctx.view.append(h("p", { class: "empty" }, tr("Niente di nascosto."))); return; }
  ctx.view.append(h("div", { class: "dup-group wrap" }, d.id.map((id) => h("div", { class: "dup-item" },
    h("img", { src: `/api/thumb/${id}`, loading: "lazy", alt: "" }),
    h("button", { class: "btn small", onclick: async (e) => { await api.post("/api/assets/hide", { ids: [id], value: 0 }); e.target.closest(".dup-item").remove(); ctx.libraryChanged(); } }, tr("Ripristina"))))));
}

// ---------------------------------------------------------------- Importa
export async function importa(ctx) {
  let stop = false;
  const root = h("div", { class: "narrow" });
  ctx.view.innerHTML = "";
  ctx.view.append(h("div", { class: "page-head" }, h("div", {}, h("h1", {}, tr("Importa foto")),
    h("p", { class: "muted" }, tr("Copia le foto nuove dal telefono (o da una cartella) nella libreria, ordinate per anno e mese. Prima ti mostro il piano; il telefono non viene mai svuotato e nessun file esistente viene sovrascritto.")))), root);

  async function chooser() {
    const src = await api.get("/api/import/sources");
    root.innerHTML = "";
    if (!src.online) { root.append(h("div", { class: "notice warn" }, tr("Collega l'hard disk: la libreria ({root}) non è raggiungibile.", { root: src.root }))); }
    const last = L.n ? fmt.day(L.t[0]) : null;
    const since = h("input", { class: "input", type: "date" });
    root.append(h("div", { class: "field-row" }, h("label", { class: "field-label" }, tr("Importa solo dal giorno (facoltativo)")), since,
      last ? h("span", { class: "muted small" }, tr("L'ultima foto in libreria è di {date}. Le foto già presenti vengono comunque saltate.", { date: last })) : null));

    // telefono
    const phone = h("section", { class: "panel" }, h("h2", { html: `${icon("phone", 20)} ${tr("Telefono Android via USB")}` }));
    const ready = src.devices.filter((d) => d.state === "device");
    if (!src.adb) phone.append(h("p", { class: "muted" }, tr("Serve adb: installalo dal Terminale con  brew install android-platform-tools")));
    else if (!src.devices.length) phone.append(h("ol", { class: "steps" },
      h("li", {}, tr("Sul telefono: Impostazioni → Informazioni sul telefono → tocca 7 volte “Numero build” per attivare le Opzioni sviluppatore.")),
      h("li", {}, tr("Impostazioni → Sistema → Opzioni sviluppatore → attiva “Debug USB”.")),
      h("li", {}, tr("Collega il telefono al Mac con il cavo, sbloccalo e conferma “Consenti debug USB”."))),
      h("button", { class: "btn", onclick: chooser, html: `${icon("refresh", 16)} ${tr("Ho collegato il telefono")}` }));
    else {
      for (const d of src.devices) if (d.state !== "device") phone.append(h("div", { class: "notice warn" }, `${d.model}: ${d.state === "unauthorized" ? tr("sblocca il telefono e conferma “Consenti debug USB”") : d.state}`));
      if (!ready.length) phone.append(h("button", { class: "btn", onclick: chooser, html: `${icon("refresh", 16)} ${tr("Riprova")}` }));
    }
    if (ready.length) {
      const sel = h("select", { class: "input" }, ready.map((d) => h("option", { value: d.serial }, d.model)));
      const checks = Object.entries(src.groups).map(([k, label]) => h("label", { class: "check" }, h("input", { type: "checkbox", value: k, checked: k === "camera" }), label));
      phone.append(ready.length > 1 ? sel : h("p", {}, h("b", {}, ready[0].model), " " + tr("collegato")),
        h("div", { class: "check-row" }, checks),
        h("button", { class: "btn primary", disabled: !src.online, onclick: () => plan({ type: "adb", serial: sel.value, groups: checks.map((c) => c.firstChild).filter((c) => c.checked).map((c) => c.value) }, since.value) }, tr("Analizza il telefono")));
    }
    root.append(phone);

    // cartella
    const path = h("input", { class: "input grow", type: "text", placeholder: tr("/percorso/della/cartella") });
    root.append(h("section", { class: "panel" }, h("h2", { html: `${icon("folder", 20)} ${tr("Da una cartella")}` }),
      h("p", { class: "muted" }, tr("Scheda SD della fotocamera, una cartella copiata con OpenMTP, un archivio scompattato…")),
      h("div", { class: "row" }, path, h("button", { class: "btn", onclick: async () => { try { const r = await api.post("/api/import/choose-folder"); if (r.path) path.value = r.path; } catch (e) { toast(e.message); } } }, tr("Scegli…"))),
      src.folders.length ? h("div", { class: "chip-row" }, src.folders.map((f) => h("button", { class: "chip", onclick: () => (path.value = f.path) }, f.label))) : null,
      h("button", { class: "btn primary", disabled: !src.online, onclick: () => path.value.trim() ? plan({ type: "folder", path: path.value.trim() }, since.value) : toast(tr("Indica una cartella")) }, tr("Analizza la cartella"))));
  }

  async function plan(source, since) {
    root.innerHTML = `<div class="panel"><h2>${tr("Confronto con la libreria…")}</h2><div class="loading-bar"></div><p class="muted">${tr("Leggo l'elenco dei file e le date di scatto. Non sto copiando nulla.")}</p></div>`;
    let p;
    try { p = await api.post("/api/import/plan", { source, since: since || null }); }
    catch (e) { toast(e.message, 6000); return chooser(); }
    if (stop) return;
    root.innerHTML = "";
    const picked = new Set(p.months.map((m) => m.month));
    const totals = () => { const ms = p.months.filter((m) => picked.has(m.month)); return { n: ms.reduce((s, m) => s + m.count, 0), b: ms.reduce((s, m) => s + m.bytes, 0) }; };
    const go = h("button", { class: "btn primary" });
    const warn = h("div", {});
    const refresh = () => {
      const t = totals();
      go.textContent = t.n ? tr("Copia {files} ({size}) nella libreria", { files: fmt.plural(t.n, "file", "file"), size: fmt.bytes(t.b) }) : tr("Niente da copiare");
      go.disabled = !t.n || t.b > p.free;
      warn.innerHTML = t.b > p.free ? `<div class="notice warn">${tr("Spazio insufficiente: servono {need}, liberi {free}. Deseleziona qualche mese.", { need: fmt.bytes(t.b), free: fmt.bytes(p.free) })}</div>` : "";
    };
    root.append(h("section", { class: "panel" },
      h("h2", {}, tr("Piano di import da {source}", { source: p.label })),
      h("div", { class: "stats" },
        stat(fmt.num(p.found), tr("file trovati")), stat(fmt.num(p.present), tr("già in libreria")),
        stat(fmt.num(p.new), tr("nuovi")), stat(fmt.bytes(p.bytes), tr("da copiare")), stat(fmt.bytes(p.free), tr("liberi sul disco"))),
      p.new ? h("table", { class: "table" },
        h("thead", {}, h("tr", {}, h("th", {}, ""), h("th", {}, tr("Cartella di destinazione")), h("th", { class: "num" }, tr("File")), h("th", { class: "num" }, tr("Dimensione")), h("th", {}, tr("Periodo")))),
        h("tbody", {}, p.months.map((m) => h("tr", {},
          h("td", {}, h("input", { type: "checkbox", checked: true, "aria-label": m.month, onchange: (e) => { e.target.checked ? picked.add(m.month) : picked.delete(m.month); refresh(); } })),
          h("td", {}, h("code", {}, `${m.month.slice(0, 4)}/${m.month}/`), m.renamed ? h("small", { class: "muted" }, " · " + tr("{n} con nome già usato: salvati come “nome (2)”", { n: m.renamed })) : null),
          h("td", { class: "num" }, fmt.num(m.count) + (m.videos ? ` (${fmt.plural(m.videos, "video", "video")})` : "")),
          h("td", { class: "num" }, fmt.bytes(m.bytes)),
          h("td", {}, [m.first, m.last].map((d) => fmt.short(Date.parse(d + "Z") / 1000)).join(" → "))))))
        : h("p", { class: "empty" }, tr("È già tutto in libreria: niente di nuovo da copiare.")),
      warn,
      h("p", { class: "muted small" }, tr("Destinazione: {root}. Ogni file viene copiato in un'area di appoggio e confrontato con l'originale tramite la sua impronta (MD5): entra nella cartella del suo mese solo se la copia è identica bit per bit. Al termine parte l'indicizzazione dei nuovi arrivi.", { root: p.root })),
      h("div", { class: "row end" }, h("button", { class: "btn", onclick: chooser }, tr("Indietro")), go)));
    go.onclick = async () => {
      const t = totals();
      const ok = await dialog({ title: tr("Avviare la copia?"), body: tr("Sto per scrivere {files} ({size}) in {root}. Non scollegare né il disco né il telefono finché non ha finito.", { files: fmt.plural(t.n, "file nuovo", "file nuovi"), size: fmt.bytes(t.b), root: p.root }), actions: [{ label: tr("Annulla"), value: null }, { label: tr("Avvia la copia"), value: true, primary: true }] });
      if (!ok) return;
      try { await api.post("/api/import/run", { plan_id: p.id, months: [...picked] }); progress(); } catch (e) { toast(e.message, 6000); }
    };
    refresh();
  }

  function progress() {
    root.innerHTML = "";
    const box = h("section", { class: "panel" });
    root.append(box);
    const tick = async () => {
      if (stop) return;
      const s = await api.get("/api/status");
      const j = s.job;
      if (j.running) {
        const pct = j.total ? Math.round((j.done / j.total) * 100) : 0;
        const amount = j.phase === "copy" ? fmt.of(j.done, j.total, fmt.bytes) : j.total ? fmt.of(j.done, j.total) : "";
        box.innerHTML = `<h2>${esc(j.label)}</h2><div class="bar"><i style="width:${pct}%"></i></div><p class="muted">${amount}${j.eta ? " · " + fmt.eta(j.eta) : ""}</p><p class="muted small">${esc(j.current || "")}</p>`;
        box.append(h("button", { class: "btn", onclick: () => api.post("/api/job/stop") }, tr("Interrompi")));
        setTimeout(tick, 1000);
      } else {
        const r = j.result || {};
        box.innerHTML = j.failed ? `<h2>${tr("Import interrotto")}</h2><div class="notice warn">${esc(j.failed)}</div>` :
          `<h2>${tr("Import completato")}</h2><div class="stats"></div>`;
        if (!j.failed) $(".stats", box).append(stat(fmt.num(r.copied || 0), tr("file copiati")), stat(fmt.num(r.verified ?? r.copied ?? 0), tr("verificati identici")), stat(fmt.num(r.skipped || 0), tr("saltati")), stat(fmt.num(r.failed || 0), tr("non copiati")));
        if (j.error_count) box.append(h("ul", { class: "errors" }, j.errors.map((e) => h("li", {}, h("b", {}, e.file), " — ", e.error))));
        box.append(h("div", { class: "row end" }, h("button", { class: "btn", onclick: chooser }, tr("Nuovo import")), h("a", { class: "btn primary", href: "#/foto" }, tr("Vai alle foto"))));
        ctx.libraryChanged();
      }
    };
    tick();
  }

  const s = await api.get("/api/status");
  if (s.job.running && s.job.kind === "import") progress(); else await chooser();
  return () => { stop = true; };
}

function excludeBox(ctx, cfg) {
  const area = h("textarea", { class: "input area", rows: "3", placeholder: tr("Una cartella per riga, es. Screenshot"), "aria-label": tr("Cartelle escluse") });
  area.value = (cfg.config.exclude_dirs || []).join("\n");
  const tops = [...new Set(L.folders.map((f) => f.split("/")[0]))].filter((f) => !/^\d{4}$/.test(f));
  const save = async () => {
    const before = new Set((cfg.config.exclude_dirs || []).map((d) => d.toLowerCase()));
    const dirs = area.value.split("\n").map((s) => s.trim()).filter(Boolean);
    try {
      const r = await api.post("/api/settings", { exclude_dirs: dirs });
      const removed = [...before].some((d) => !r.config.exclude_dirs.map((x) => x.toLowerCase()).includes(d));
      toast(r.purged ? fmt.plural(r.purged, "elemento tolto dall'indice (i file restano sul disco)", "elementi tolti dall'indice (i file restano sul disco)") : removed ? tr("Salvato: premi “Aggiorna la libreria” per indicizzare le cartelle riammesse") : tr("Cartelle escluse salvate"), 5000);
      await ctx.libraryChanged();
      ctx.reload();
    } catch (e) { toast(e.message, 5000); }
  };
  return h("div", {},
    h("label", { class: "field-label" }, tr("Cartelle escluse dall'indicizzazione")), area,
    tops.length ? h("div", { class: "chip-row" }, tops.map((f) => h("button", { class: "chip", title: tr("Aggiungi alle escluse"), onclick: () => { const cur = area.value.split("\n").map((s) => s.trim()).filter(Boolean); if (!cur.includes(f)) area.value = [...cur, f].join("\n"); } }, `+ ${f}`))) : null,
    h("div", { class: "row" }, h("button", { class: "btn", onclick: save }, tr("Salva le esclusioni")),
      h("span", { class: "muted small" }, tr("Percorsi relativi alla cartella delle foto. Le cartelle escluse non compaiono in libreria, ricerca, persone e mappa; sul disco restano come sono."))),
    outsideBox(ctx, cfg), mapsBox(cfg));
}

function mapsBox(cfg) {
  const on = h("input", { type: "checkbox", checked: cfg.config.maps_online !== false });
  on.addEventListener("change", async () => {
    try { await api.post("/api/settings", { maps_online: on.checked }); toast(on.checked ? tr("I luoghi sconosciuti verranno cercati su OpenStreetMap") : tr("Ricerca dei luoghi solo sul Mac")); }
    catch (e) { toast(e.message, 5000); }
  });
  return h("div", { class: "subsection" },
    h("label", { class: "field-label" }, tr("Ricerca dei luoghi")),
    h("label", { class: "check" }, on, h("span", {}, tr("Cerca su OpenStreetMap i nomi di luogo che l'app non conosce (vie, piazze, fermate, locali)"))),
    h("p", { class: "muted small" }, tr("A OpenStreetMap viaggia solo il testo che cerchi, mai le coordinate delle foto: il confronto con le foto avviene sul Mac.")));
}

function outsideBox(ctx, cfg) {
  const area = h("textarea", { class: "input area", rows: "2", placeholder: tr("Una cartella per riga, es. Scansioni"), "aria-label": tr("Cartelle fuori dalla home") });
  area.value = (cfg.config.timeline_exclude || []).join("\n");
  const save = async () => {
    try {
      await api.post("/api/settings", { timeline_exclude: area.value.split("\n").map((s) => s.trim()).filter(Boolean) });
      toast(tr("Salvato"));
      await ctx.libraryChanged();
    } catch (e) { toast(e.message, 5000); }
  };
  return h("div", { class: "subsection" },
    h("label", { class: "field-label" }, tr("Cartelle fuori dalla home")), area,
    h("div", { class: "row" }, h("button", { class: "btn", onclick: save }, tr("Salva")),
      h("span", { class: "muted small" }, tr("Restano indicizzate e si aprono da Cartelle e dalla ricerca, ma non compaiono nella timeline di Foto né in “In questo giorno”."))));
}

const stat = (value, label) => h("div", { class: "stat" }, h("b", {}, value), h("small", {}, label));

// ---------------------------------------------------------------- Impostazioni
// link creati con "Condividi": restano qui finché non li togli; quelli scaduti si vedono attenuati
function sharesPanel(ctx, shares) {
  const now = Date.now() / 1000;
  const row = (x) => {
    const expired = x.expires_ts && x.expires_ts < now;
    const when = [fmt.dayMonth(x.created_ts), fmt.plural(x.count || 0, "elemento", "elementi"),
      x.expires_ts ? (expired ? tr("scaduto") : tr("scade il {date}", { date: fmt.dayMonth(x.expires_ts) })) : null].filter(Boolean).join(" · ");
    return h("div", { class: "share-row" + (expired ? " expired" : "") },
      h("div", { class: "meta" }, h("b", { title: x.name }, (x.name || "").replace(/\.zip$/i, "")), h("span", { class: "muted small" }, when)),
      linkBox(x.link),
      h("button", { class: "icon-btn", title: tr("Togli dall'elenco (il trasferimento su SwissTransfer resta)"), "aria-label": tr("Togli dall'elenco"), html: icon("x", 18),
        onclick: async () => { await api.del(`/api/shares/${x.id}`); ctx.reload(); } }));
  };
  // i link scaduti non servono più: restano consultabili, ma chiusi sotto "Mostra scaduti"
  const isExpired = (x) => x.expires_ts && x.expires_ts < now;
  const active = shares.filter((x) => !isExpired(x)), expired = shares.filter(isExpired);
  return h("section", { class: "panel" }, h("h2", {}, tr("Condivisioni")),
    active.length ? h("div", {}, active.map(row)) : h("p", { class: "muted" }, expired.length ? tr("Nessun link attivo.") : tr("I link creati con “Condividi” compaiono qui, con la data di scadenza.")),
    expired.length ? h("details", { class: "shares-expired" }, h("summary", {}, tr("Mostra scaduti ({n})", { n: expired.length })), h("div", {}, expired.map(row))) : null);
}

export async function impostazioni(ctx) {
  let stop = false;
  ctx.view.innerHTML = "";
  const root = h("div", { class: "narrow" });
  ctx.view.append(h("div", { class: "page-head" }, h("h1", {}, tr("Impostazioni"))), root);
  const [st, cfg, sh] = await Promise.all([api.get("/api/status"), api.get("/api/settings"), api.get("/api/shares").catch(() => ({ shares: [] }))]);

  const jobBox = h("div", {});
  const drawJob = (s) => {
    const j = s.job;
    jobBox.innerHTML = "";
    if (j.running) {
      const pct = j.total ? Math.round((j.done / j.total) * 100) : 0;
      jobBox.append(h("p", {}, h("b", {}, j.label)), h("div", { class: "bar" }, h("i", { style: { width: pct + "%" } })),
        h("p", { class: "muted" }, `${j.total ? fmt.of(j.done, j.total) : ""}${j.eta ? " · " + fmt.eta(j.eta) : ""}`),
        h("button", { class: "btn", onclick: () => api.post("/api/job/stop") }, tr("Interrompi (riprende da dove era)")));
    } else {
      const pending = s.counts.pending;
      jobBox.append(h("p", { class: "muted" }, j.failed ? tr("Ultimo tentativo fallito: {error}", { error: j.failed }) : pending ? fmt.plural(pending, "elemento ancora da analizzare.", "elementi ancora da analizzare.") : tr("Tutto analizzato.")
        + (s.last_index ? " " + tr("Ultimo aggiornamento: {date}.", { date: new Date(s.last_index * 1000).toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" }) }) : "")),
        h("button", { class: "btn primary", disabled: !s.online, onclick: () => ctx.startIndex(), html: `${icon("refresh", 16)} ${tr("Aggiorna la libreria")}` }));
    }
    if (j.error_count) jobBox.append(h("details", {}, h("summary", {}, fmt.plural(j.error_count, "file con errore", "file con errori")), h("ul", { class: "errors" }, j.errors.map((e) => h("li", {}, h("b", {}, e.file), " — ", e.error)))));
  };
  drawJob(st);
  const poll = async () => { if (stop) return; try { drawJob(await api.get("/api/status")); } catch {} setTimeout(poll, 2000); };
  setTimeout(poll, 2000);

  const pathInput = h("input", { class: "input grow", value: cfg.config.library_root });
  const language = h("select", { class: "input", "aria-label": tr("Lingua") },
    [["auto", tr("Come il Mac")], ["it", "Italiano"], ["en", "English"]].map(([v, name]) => h("option", { value: v, selected: v === cfg.config.language }, name)));
  language.onchange = async () => {
    try { await api.post("/api/settings", { language: language.value }); location.reload(); }
    catch (e) { toast(e.message); language.value = cfg.config.language; }
  };
  root.append(
    h("section", { class: "panel" }, h("h2", {}, tr("Libreria")),
      h("div", { class: "stats" }, stat(fmt.num(st.counts.photos), plural(st.counts.photos, "foto", "foto")), stat(fmt.num(st.counts.videos), plural(st.counts.videos, "video", "video")), stat(fmt.num(st.counts.geotagged), tr("con posizione")), stat(fmt.num(st.counts.people), tr("persone")), stat(fmt.bytes(st.counts.bytes), tr("sul disco"))),
      h("label", { class: "field-label" }, tr("Cartella delle foto")),
      h("div", { class: "row" }, pathInput, h("button", { class: "btn", onclick: async () => { try { await api.post("/api/settings", { library_root: pathInput.value.trim() }); toast(tr("Cartella salvata")); ctx.reload(); } catch (e) { toast(e.message); } } }, tr("Salva"))),
      h("p", { class: "muted small" }, st.online ? tr("Disco collegato · {free} liberi di {total}", { free: fmt.bytes(st.disk.free), total: fmt.bytes(st.disk.total) }) : tr("Disco non collegato: puoi sfogliare le miniature, ma non aprire gli originali.")),
      h("p", { class: "muted small" }, tr("L'app legge soltanto: non modifica, sposta o cancella mai i file della libreria. L'unica scrittura è l'import, quando lo avvii tu.")),
      excludeBox(ctx, cfg)),
    h("section", { class: "panel" }, h("h2", {}, tr("Analisi delle foto")), jobBox,
      st.models ? null : h("div", { class: "notice warn" }, tr("Modelli per ricerca e volti non ancora scaricati: li sto scaricando in background (1,7 GB)."))),
    h("section", { class: "panel" }, h("h2", {}, tr("Volti")),
      h("p", { class: "muted" }, tr("Se trovi la stessa persona divisa in troppi gruppi abbassa la soglia; se persone diverse finiscono insieme alzala. I nomi che hai già dato restano.")),
      (() => {
        const range = h("input", { type: "range", min: "0.35", max: "0.7", step: "0.01", value: cfg.config.face_similarity });
        const out = h("output", {}, String(cfg.config.face_similarity));
        range.addEventListener("input", () => (out.textContent = range.value));
        return h("div", { class: "row" }, h("label", { class: "field-label" }, tr("Soglia di somiglianza")), range, out,
          h("button", { class: "btn", onclick: async (e) => { e.target.disabled = true; await api.post("/api/settings", { face_similarity: +range.value }); const r = await api.post("/api/people/recluster"); toast(tr("Raggruppamento rifatto: {n} nuovi gruppi", { n: r.new_people ?? 0 })); e.target.disabled = false; } }, tr("Rifai il raggruppamento")));
      })()),
    sharesPanel(ctx, sh.shares),
    h("section", { class: "panel" }, h("h2", {}, tr("Lingua")), h("div", { class: "row" }, language,
      h("span", { class: "muted small" }, tr("Vale per l'interfaccia, i nomi dei luoghi e le ricerche.")))),
    h("section", { class: "panel" }, h("h2", {}, tr("Spazio usato sul Mac")),
      h("div", { class: "stats" }, stat(fmt.bytes(cfg.sizes.thumbs), tr("miniature")), stat(fmt.bytes(cfg.sizes.previews), tr("anteprime grandi (max {size})", { size: fmt.bytes(cfg.sizes.previews_max) })), stat(fmt.bytes(cfg.sizes.faces), tr("volti")), stat(fmt.bytes(cfg.sizes.db), tr("database")), stat(fmt.bytes(cfg.sizes.models), tr("modelli"))),
      h("p", { class: "muted small" }, cfg.data_dir),
      h("p", { class: "muted small" }, cfg.backups?.length ? tr("Copia di sicurezza del database: {copies} nella cartella backups (ultima: {last}). Ne viene fatta una nuova solo quando apri l'app e qualcosa è cambiato.", { copies: fmt.plural(cfg.backups.length, "copia", "copie"), last: cfg.backups.at(-1) }) : tr("Copia di sicurezza del database: viene fatta quando apri l'app e qualcosa è cambiato.")),
      h("div", { class: "row" }, h("button", { class: "btn", onclick: async () => { await api.post("/api/cache/clear-previews"); toast(tr("Cache svuotata")); ctx.reload(); } }, tr("Svuota le anteprime grandi")),
        h("a", { class: "btn", href: "#/nascoste" }, tr("Elementi nascosti")))));
  return () => { stop = true; };
}
