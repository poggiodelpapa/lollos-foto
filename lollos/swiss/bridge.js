// Iniettato da Lollos Foto nella finestra di SwissTransfer: individua il link del trasferimento appena
// compare e lo lascia in window.__lollosFound, da dove la finestra lo legge. Legge soltanto la pagina.
(() => {
  if (window.__lollosBridge) return;
  window.__lollosBridge = true;
  // il link di download: /dl/<uuid> (oggi), /d/<uuid> (in passato)
  const LINK = /https:\/\/(?:www\.)?swisstransfer\.com\/(?:dl|d|download)\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
  // la scadenza, in italiano o in inglese: "18.11.2026", "18 nov 2026", "Nov 18, 2026"
  const MONTH = "(?:gen|jan|feb|mar|apr|mag|may|giu|jun|lug|jul|ago|aug|set|sep|ott|oct|nov|dic|dec)[a-z]*\\.?";
  const DATE = new RegExp(`\\d{1,2}[./]\\d{1,2}[./]\\d{4}|\\d{1,2}\\s+${MONTH}\\s+\\d{4}|\\b${MONTH}\\s+\\d{1,2},?\\s+\\d{4}`, "i");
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
  // data di scadenza, se la pagina la scrive vicino a "scade"/"scadenza"/"disponibile fino"
  const expiry = () => {
    const text = document.body?.innerText || "";  // solo una volta, quando il link c'è già
    const at = text.search(/scad|valid|disponibil|fino al|expir|available until/i);  // "scadrà il giorno 18 nov 2026"
    const m = DATE.exec(at >= 0 ? text.slice(at, at + 160) : "");
    return m ? m[0] : null;
  };
  const check = () => {
    if (sent) return;
    const link = find();
    if (!link) return;
    sent = true;
    window.__lollosFound = { link, expires: expiry() };
    window.dispatchEvent(new Event("lollos:link")); // per un eventuale ritocco personale (vedi swisswin.py)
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
})();
