// Iniettato da Lollos Foto nella finestra di SwissTransfer: individua il link del trasferimento appena
// compare e lo lascia in window.__lollosFound, da dove la finestra lo legge. Legge soltanto la pagina.
(() => {
  if (window.__lollosBridge) return;
  window.__lollosBridge = true;
  document.documentElement.classList.add("lollos");
  // il link di download: /dl/<uuid> (oggi), /d/<uuid> (in passato)
  const LINK = /https:\/\/(?:www\.)?swisstransfer\.com\/(?:dl|d|download)\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
  const DATE = /(\d{1,2})[./](\d{1,2})[./](\d{4})|(\d{1,2})\s+(gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic)[a-z]*\.?\s+(\d{4})/i;
  let sent = false;

  // Dove può stare il link: un campo, un collegamento o (com'è oggi nella pagina finale) il testo di un
  // paragrafo, <div><p class="truncate">https://…/dl/…</p></div>. textContent non ricalcola l'impaginazione:
  // anche ripetuto spesso durante il caricamento costa pochissimo.
  const find = () => {
    for (const el of document.querySelectorAll("input, textarea")) { const m = LINK.exec(el.value || ""); if (m) return m[0]; }
    for (const a of document.querySelectorAll("a[href]")) { const m = LINK.exec(a.href); if (m) return m[0]; }
    const m = LINK.exec((document.querySelector("main") || document.body)?.textContent || "");
    return m ? m[0] : null;
  };
  // l'elemento che mostra il link nella pagina finale (campo o paragrafo)
  const linkElement = (root) =>
    [...root.querySelectorAll("input, textarea")].find((el) => LINK.test(el.value || "")) ||
    [...root.querySelectorAll("p, span, div, a, code")].find((el) => el.childElementCount === 0 && LINK.test(el.textContent));
  // data di scadenza, se la pagina la scrive vicino a "scade"/"scadenza"/"disponibile fino"
  const expiry = () => {
    const text = document.body?.innerText || "";  // solo una volta, quando il link c'è già
    const at = text.search(/scad|valid|disponibil|fino al/i);  // "scadrà il giorno 18 nov 2026"
    const m = DATE.exec(at >= 0 ? text.slice(at, at + 160) : "");
    return m ? m[0] : null;
  };
  const check = () => {
    if (sent) return;
    const link = find();
    if (!link) return;
    sent = true;
    window.__lollosFound = { link, expires: expiry() };
    try { finalPage(); } catch (e) { /* solo grafica: se non riesce, la pagina resta com'è */ }
  };

  // Pagina finale "Il tuo trasferimento è pronto!". Struttura del sito (componente della pagina finale):
  //   riquadro > [ colonna: [illustrazione, titolo h1, testo, riga del link, scadenza…], spaziatore vuoto,
  //   link "Nuovo trasferimento ?" ]  e accanto il riquadro "Scarica l'applicazione mobile" con il QR.
  // Qui: il logo di Lollos al posto dell'illustrazione, via spaziatore e riquadro dell'app.
  const finalPage = () => {
    const main = document.querySelector("main");
    const field = linkElement(main);
    if (!field) return;
    // "Copia il link" (nella stessa riga del link): il pulsante Copia lo propone Lollos
    const row = field.closest("div:has(button)");
    if (row) for (const b of row.querySelectorAll("button")) b.classList.add("lollos-hide");
    const heading = [...main.querySelectorAll("h1, h2")].filter((h) => h.compareDocumentPosition(field) & Node.DOCUMENT_POSITION_FOLLOWING).pop();
    if (!heading) return;
    const art = heading.previousElementSibling;
    if (art && !art.textContent.trim()) art.classList.add("lollos-hide");
    if (window.__lollosLogo && !main.querySelector(".lollos-logo"))
      heading.before(Object.assign(document.createElement("img"), { src: window.__lollosLogo, alt: "", className: "lollos-logo" }));
    // il riquadro: il primo antenato della colonna che contiene un link o pulsante fuori dalla colonna
    // (il "Nuovo trasferimento ?")
    const stack = heading.parentElement;
    let screen = stack.parentElement;
    while (screen && screen !== main && ![...screen.querySelectorAll("a[href], button")].some((x) => !stack.contains(x))) screen = screen.parentElement;
    if (!screen || screen === main) return;
    for (const el of screen.children) {
      if (!el.textContent.trim() && !el.querySelector("img, svg, input")) el.classList.add("lollos-hide");  // spaziatore
      else if (el.matches("a[href], button")) el.classList.add("lollos-next");
    }
    // il riquadro dell'app per telefono, accanto
    for (const el of screen.parentElement?.children || []) if (el !== screen && /applicazione|app mobile|mobile app/i.test(el.textContent)) el.classList.add("lollos-hide");
    for (let el = screen; el && el !== main; el = el.parentElement) el.classList.add("lollos-fit");
    document.documentElement.classList.add("lollos-done");
  };

  // Leggero di proposito: durante il caricamento la pagina cambia di continuo e il JavaScript del sito che
  // spedisce i pezzi del file non va rallentato. Al massimo un controllo ogni 150 ms dopo un cambiamento,
  // più uno ogni 2 secondi per sicurezza.
  let pending = false;
  const schedule = () => {
    if (sent || pending) return;
    pending = true;
    setTimeout(() => { pending = false; check(); }, 150);
  };
  new MutationObserver(schedule).observe(document.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ["value", "href"] });
  document.addEventListener("input", schedule, true);
  setInterval(check, 2000);
  check();

  // Schermata "È in corso un trasferimento". Struttura del sito:
  //   riquadro > [ [titolo h2, "3 MB / 21.5 MB", velocità…], [percentuale animata], [frase a caso], [Annulla] ]
  // Al posto della percentuale animata e della frase: una barra come in Lollos con
  // "Caricamento 14% · 3 MB di 21,5 MB". React spezza i testi in più nodi ("14" + "%"): li leggo per elemento.
  const PCT = /^\s*(\d{1,3})\s*%\s*$/;
  const SIZE = /^\s*([\d.,]+\s*[KMGT]?B)\s*\/\s*([\d.,]+\s*[KMGT]?B)\s*$/i;
  const byText = (root, rx) => [...root.querySelectorAll("p, span, div, text, tspan")].find((el) => el.childElementCount === 0 && rx.test(el.textContent));
  let ui = null;
  const progress = () => {
    const main = document.querySelector("main");
    if (!main) return;
    if (ui && !ui.pct.isConnected) { ui.bar.remove(); ui = null; }
    if (!ui) {
      const pct = byText(main, PCT);
      if (!pct) return;
      let screen = pct.parentElement;
      while (screen && screen !== main && !screen.querySelector("button")) screen = screen.parentElement;
      if (!screen || screen === main) return;
      const size = byText(screen, SIZE);
      const top = size && [...screen.children].find((c) => c.contains(size));
      for (const c of screen.children) if (c !== top && !c.querySelector("button")) c.classList.add("lollos-hide");
      size?.classList.add("lollos-hide");
      for (const b of screen.querySelectorAll("button")) b.classList.add("lollos-cancel");
      const fill = document.createElement("i");
      const line = document.createElement("p");
      const bar = document.createElement("div");
      bar.className = "lollos-progress";
      bar.append(Object.assign(document.createElement("div"), { className: "lollos-bar" }), line);
      bar.firstChild.append(fill);
      (top || screen.firstElementChild).after(bar);
      screen.classList.add("lollos-uploading");
      ui = { pct, size, fill, line, bar };
    }
    const p = Math.min(100, +(PCT.exec(ui.pct.textContent)?.[1] || 0));
    const m = ui.size && SIZE.exec(ui.size.textContent);
    ui.fill.style.width = p + "%";
    ui.line.textContent = `Caricamento ${p}%` + (m ? ` · ${m[1].replace(".", ",")} di ${m[2].replace(".", ",")}` : "");
  };
  setInterval(progress, 400);
})();
