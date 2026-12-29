// Griglia "giustificata" e virtualizzata: impagina migliaia di foto ma tiene nel DOM solo
// le sezioni vicine alla finestra.
import { L, h, fmt, icon, selection, placeOf, subtypeIs, dayHash, tr } from "./core.js";

const GAP = 4;
const HEAD = 46;

export class Grid {
  // items: indici in L nell'ordine da mostrare. grouped: sezioni per giorno (serve ordine per data).
  // dayLinks: la data di ogni giorno porta a quel giorno nella timeline (come nel visualizzatore)
  constructor(scroller, host, { items, grouped = true, onOpen, empty = tr("Nessuna foto qui."), scrubber = true, dayLinks = false }) {
    Object.assign(this, { scroller, host, items, grouped, onOpen, empty, dayLinks, wantScrubber: scrubber });
    this.el = h("div", { class: "grid" });
    // le miniature entrano in dissolvenza solo la prima volta: tornando su una sezione già vista compaiono subito
    this.el.addEventListener("load", (e) => {
      const t = e.target;
      if (t.tagName === "IMG") { t.classList.add("ok"); seen.add(t.dataset.id); }
    }, true);
    this.host.append(this.el);
    this.sections = [];
    this.live = new Map();
    this.onScroll = () => { if (!this.raf) this.raf = requestAnimationFrame(() => { this.raf = 0; this.render(); }); };
    this.onSelect = () => this.paintSelection();
    this.ro = new ResizeObserver(() => { if (this.el.clientWidth !== this.width) this.relayout(); });
    this.ro.observe(this.el);
    scroller.addEventListener("scroll", this.onScroll, { passive: true });
    selection.listeners.add(this.onSelect);
    this.el.addEventListener("click", (e) => this.click(e));
    this.relayout();
  }

  destroy() {
    this.scroller.removeEventListener("scroll", this.onScroll);
    selection.listeners.delete(this.onSelect);
    this.ro.disconnect();
    this.scrubber?.remove();
    this.el.remove();
  }

  setItems(items) { this.items = items; this.relayout(); }

  rowHeight() { const w = this.width; return w < 520 ? 104 : w < 900 ? 150 : w < 1500 ? 186 : 210; }

  relayout() {
    const W = (this.width = this.el.clientWidth);
    for (const el of this.live.values()) el.remove();
    this.live.clear();
    this.sections = [];
    this.el.querySelector(".empty")?.remove();
    if (!this.items.length) {
      this.el.style.height = "";
      this.el.append(h("p", { class: "empty" }, this.empty));
      this.scrubber?.remove();
      return;
    }
    if (!W) return;
    const H = this.rowHeight(), items = this.items, tail = this.grouped ? 14 : 0;
    let y = 0, start = 0, band = null;
    // "band": più giorni con poche foto affiancati sulla stessa riga, per non sprecare spazio
    const flush = () => { if (band) { this.sections.push(band); y += band.height; band = null; } };
    while (start < items.length) {
      let end = start + 1;
      if (this.grouped) {
        const day = Math.floor(L.t[items[start]] / 86400);
        while (end < items.length && Math.floor(L.t[items[end]] / 86400) === day) end++;
      } else end = items.length;
      const n = end - start;
      let nat = GAP * (n - 1);
      for (let p = start; p < end && nat <= W; p++) nat += ratio(items[p]) * H;
      if (this.grouped && nat <= W * 0.7) {
        const pw = Math.max(nat, W < 520 ? 124 : 190), part = { start, end, w: pw, rows: [[start, n, HEAD, H]] };
        if (band && band.used + 26 + pw <= W) { part.x = band.used + 26; band.used += 26 + pw; band.end = end; band.parts.push(part); }
        else { flush(); part.x = 0; band = { top: y, height: HEAD + H + GAP + tail, start, end, used: pw, parts: [part] }; }
      } else {
        flush();
        const rows = [];
        let ry = this.grouped ? HEAD : 0, rs = start, sum = 0;
        for (let p = start; p < end; p++) {
          sum += ratio(items[p]);
          const k = p - rs + 1;
          if (sum * H + GAP * (k - 1) >= W || p === end - 1) {
            const full = sum * H + GAP * (k - 1) >= W;
            const rh = full ? (W - GAP * (k - 1)) / sum : H;
            rows.push([rs, k, ry, rh]);
            ry += rh + GAP;
            rs = p + 1; sum = 0;
          }
        }
        this.sections.push({ top: y, height: ry + tail, start, end, parts: [{ start, end, x: 0, w: W, rows }] });
        y += ry + tail;
      }
      start = end;
    }
    flush();
    this.total = y;
    this.el.style.height = y + "px";
    this.buildScrubber();
    this.render();
  }

  render() {
    if (!this.sections.length) return;
    const top = this.scroller.scrollTop - this.el.offsetTop;
    const from = top - 900, to = top + this.scroller.clientHeight + 1400;
    let lo = 0, hi = this.sections.length - 1;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (this.sections[mid].top + this.sections[mid].height < from) lo = mid + 1; else hi = mid; }
    const keep = new Set();
    for (let s = lo; s < this.sections.length && this.sections[s].top <= to; s++) {
      keep.add(s);
      if (!this.live.has(s)) { const el = this.buildSection(s); this.live.set(s, el); this.el.append(el); }
    }
    for (const [s, el] of this.live) if (!keep.has(s)) { el.remove(); this.live.delete(s); }
    this.moveScrubber();
  }

  buildSection(s) {
    const sec = this.sections[s], items = this.items;
    let html = "";
    sec.parts.forEach((part, pi) => {
      if (this.grouped) {
        const ts = L.t[items[part.start]];
        const top = part.w < 300 ? [] : topPlaces(items.slice(part.start, part.end), part.w < 520 ? 1 : 2);
        const on = this.daySelected(part);
        html += `<div class="sec-h" style="left:${part.x.toFixed(1)}px;width:${part.w.toFixed(1)}px"><button class="sec-check${on ? " on" : ""}" data-sec="${s}" data-part="${pi}" aria-pressed="${on}" aria-label="${on ? tr("Deseleziona il giorno") : tr("Seleziona il giorno")}">${icon("check", 14)}</button>${ts && this.dayLinks ? `<a class="sec-date" href="${dayHash(items[part.start])}" title="${tr("Vai a questo giorno nella timeline")}">${fmt.day(ts)}</a>` : `<span class="sec-date">${ts ? fmt.day(ts) : tr("Senza data")}</span>`}${top.length ? `<span class="sec-place">${top.map(escHtml).join(" · ")}</span>` : ""}</div>`;
      }
      for (const [rs, n, ry, rh] of part.rows) {
        let x = part.x;
        for (let p = rs; p < rs + n; p++) {
          const i = items[p], w = ratio(i) * rh;
          html += tileHtml(i, p, x, ry, w, rh);
          x += w + GAP;
        }
      }
    });
    return h("div", { class: "sec", style: { top: sec.top + "px", height: sec.height + "px" }, html });
  }

  click(e) {
    const secBtn = e.target.closest(".sec-check");
    if (secBtn) {
      const sec = this.sections[+secBtn.dataset.sec].parts[+secBtn.dataset.part];
      const ids = []; for (let p = sec.start; p < sec.end; p++) ids.push(L.id[this.items[p]]);
      selection.set(ids, !ids.every((id) => selection.ids.has(id)));
      return;
    }
    const tile = e.target.closest(".tile");
    if (!tile) return;
    e.preventDefault();
    const pos = +tile.dataset.pos, id = L.id[this.items[pos]];
    if (e.target.closest(".tile-check") || selection.ids.size || e.metaKey || e.ctrlKey) {
      if (e.shiftKey && selection.last != null) {
        const a = this.items.findIndex((i) => L.id[i] === selection.last);
        if (a >= 0) { const [lo, hi] = a < pos ? [a, pos] : [pos, a]; selection.set(this.items.slice(lo, hi + 1).map((i) => L.id[i]), true); selection.last = id; return; }
      }
      selection.toggle(id);
    } else this.onOpen?.(pos);
  }

  paintSelection() {
    this.el.classList.toggle("selecting", selection.ids.size > 0);
    for (const t of this.el.querySelectorAll(".tile")) t.classList.toggle("selected", selection.ids.has(+t.dataset.id));
    for (const b of this.el.querySelectorAll(".sec-check")) {
      const on = this.daySelected(this.sections[+b.dataset.sec].parts[+b.dataset.part]);
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on);
      b.setAttribute("aria-label", on ? tr("Deseleziona il giorno") : tr("Seleziona il giorno"));
    }
  }

  // tutte le foto del giorno sono selezionate? (il cerchio accanto alla data diventa blu)
  daySelected(part) {
    if (!selection.ids.size) return false;
    for (let p = part.start; p < part.end; p++) if (!selection.ids.has(L.id[this.items[p]])) return false;
    return true;
  }

  // aggiorna i badge (es. cuore) senza ricostruire tutto
  refreshTiles() { for (const [s, el] of this.live) { el.remove(); this.live.delete(s); } this.render(); this.paintSelection(); }

  // ---- barra degli anni a destra
  buildScrubber() {
    this.scrubber?.remove();
    this.scrubber = null;
    if (!this.wantScrubber || !this.grouped || this.total < this.scroller.clientHeight * 4) return;
    const bar = (this.scrubber = h("div", { class: "scrubber" }));
    const track = h("div", { class: "scrub-track" });
    let lastY = -99, lastYear = null;
    for (const sec of this.sections) {
      const year = fmt.year(L.t[this.items[sec.start]]);
      if (year === lastYear) continue;
      lastYear = year;
      const pct = (sec.top / this.total) * 100;
      const px = (pct / 100) * (this.scroller.clientHeight - 120);
      if (px - lastY < 20) continue;
      lastY = px;
      track.append(h("span", { class: "scrub-year", style: { top: pct + "%" } }, String(year)));
    }
    this.thumb = h("div", { class: "scrub-thumb" });
    this.bubble = h("div", { class: "scrub-bubble" });
    track.append(this.thumb, this.bubble);
    bar.append(track);
    const seek = (e) => {
      const r = track.getBoundingClientRect();
      const f = Math.min(1, Math.max(0, (e.clientY - r.top) / r.height));
      this.scroller.scrollTop = this.el.offsetTop + f * (this.total - this.scroller.clientHeight * 0.5);
    };
    bar.addEventListener("pointerdown", (e) => { bar.setPointerCapture(e.pointerId); bar.classList.add("drag"); seek(e); });
    bar.addEventListener("pointermove", (e) => { if (bar.classList.contains("drag")) seek(e); });
    bar.addEventListener("pointerup", () => bar.classList.remove("drag"));
    this.scroller.parentElement.append(bar);
  }

  moveScrubber() {
    if (!this.scrubber) return;
    const top = Math.max(0, this.scroller.scrollTop - this.el.offsetTop);
    const f = Math.min(1, top / Math.max(1, this.total - this.scroller.clientHeight * 0.5));
    this.thumb.style.top = this.bubble.style.top = f * 100 + "%";
    let lo = 0, hi = this.sections.length - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (this.sections[mid].top <= top) lo = mid; else hi = mid - 1; }
    const ts = L.t[this.items[this.sections[lo].start]];
    this.bubble.textContent = ts ? fmt.month(ts) : "";
  }

  // Miniatura di una foto, portata in vista se è fuori schermo (per l'animazione di chiusura del visualizzatore)
  revealItem(i) {
    const pos = this.items.indexOf(i);
    if (pos < 0 || this.el.hidden) return null;
    const find = () => this.el.querySelector(`.tile[data-pos="${pos}"]`);
    const visible = (t) => { if (!t) return false; const r = t.getBoundingClientRect(), v = this.scroller.getBoundingClientRect(); return r.top >= v.top - 2 && r.bottom <= v.bottom + 2; };
    let tile = find();
    if (visible(tile)) return tile;
    const sec = this.sections.find((s) => pos >= s.start && pos < s.end);
    if (!sec) return null;
    this.scroller.scrollTop = Math.max(0, this.el.offsetTop + sec.top - 70);
    this.render();
    tile = find();
    if (tile && !visible(tile)) {
      const y = this.el.offsetTop + sec.top + parseFloat(tile.style.top);
      this.scroller.scrollTop = Math.max(0, y - this.scroller.clientHeight / 3);
      this.render();
      tile = find();
    }
    return tile;
  }

  // porta in vista una foto (riga compresa) e la evidenzia per un attimo
  scrollToItem(i) {
    const pos = this.items.indexOf(i);
    if (pos < 0) return;
    const sec = this.sections.find((s) => pos >= s.start && pos < s.end);
    if (!sec) return;
    this.scroller.scrollTop = Math.max(0, this.el.offsetTop + sec.top - 70);
    this.render();
    const t = this.el.querySelector(`.tile[data-pos="${pos}"]`);
    if (!t) return;
    const y = this.el.offsetTop + sec.top + parseFloat(t.style.top);
    if (y + t.offsetHeight > this.scroller.scrollTop + this.scroller.clientHeight - 20) {
      this.scroller.scrollTop = Math.max(0, y - this.scroller.clientHeight / 3);
      this.render();
    }
    const tile = this.el.querySelector(`.tile[data-pos="${pos}"]`);
    tile?.classList.add("focus");
    setTimeout(() => tile?.classList.remove("focus"), 2400);
  }

  scrollToTs(ts) {
    const s = this.sections.find((sec) => L.t[this.items[sec.start]] <= ts);
    if (s) this.scroller.scrollTop = this.el.offsetTop + s.top;
  }
}

const seen = new Set(); // miniature già caricate in questa sessione

// Luogo di un gruppo di foto: le città più presenti; per la prima anche il quartiere più presente ("Roma – Rione Trastevere")
export function topPlaces(idx, max = 2) {
  const places = new Map();
  for (const i of idx) {
    const pl = placeOf(i);
    if (!pl) continue;
    const c = places.get(pl[0]) || { n: 0, d: new Map() };
    c.n++;
    if (pl[4]) c.d.set(pl[4], (c.d.get(pl[4]) || 0) + 1);
    places.set(pl[0], c);
  }
  return [...places].sort((a, b) => b[1].n - a[1].n).slice(0, max).map(([city, c], k) => {
    const d = k === 0 && c.d.size ? [...c.d].sort((a, b) => b[1] - a[1])[0][0] : null;
    return d ? `${city} – ${d}` : city;
  });
}

const escHtml = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const ratio = (i) => Math.min(2.4, Math.max(0.56, L.w[i] / L.h[i] || 1.33));

export function tileHtml(i, pos, x, y, w, hgt) {
  const id = L.id[i];
  let badges = "";
  if (L.k[i] === 1) badges += `<span class="badge">${icon("play", 10, true)} ${L.d[i] ? fmt.dur(L.d[i]) : ""}</span>`;
  else if (L.m[i]) badges += `<span class="badge" title="Motion Photo">${icon("play", 10)}</span>`;
  else if (subtypeIs(i, "pano360")) badges += `<span class="badge">360°</span>`;
  else if (L.k[i] === 2) badges += `<span class="badge">RAW</span>`;
  if (L.s[i] > 1) badges += `<span class="badge" title="${tr("{n} versioni dello stesso scatto", { n: L.s[i] })}">${icon("layers", 11)} ${L.s[i]}</span>`;
  const fav = L.f[i] ? `<span class="fav">${icon("heart", 14, true)}</span>` : "";
  const sel = selection.ids.has(id) ? " selected" : "";
  const img = L.th[i] ? `<img src="/api/thumb/${id}" data-id="${id}" decoding="async" alt=""${seen.has(String(id)) ? ' class="ok"' : ""}>` : `<span class="tile-wait"></span>`;
  return `<button type="button" class="tile${sel}" data-pos="${pos}" data-id="${id}" style="left:${x.toFixed(1)}px;top:${y.toFixed(1)}px;width:${w.toFixed(1)}px;height:${hgt.toFixed(1)}px">${img}<span class="tile-check">${icon("check", 14)}</span><span class="badges">${badges}</span>${fav}</button>`;
}
