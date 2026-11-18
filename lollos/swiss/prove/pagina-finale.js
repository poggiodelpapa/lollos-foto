// Usato da `python -m lollos.swisswin --prova`: ricostruisce la pagina «Il tuo trasferimento è pronto!»
// (illustrazione, link in <p class="truncate">, «Copia il link», scadenza, «Nuovo trasferimento?» e il
// riquadro dell'app con il QR). Se il sito cambia struttura, va aggiornata insieme a bridge.js.
(() => {
  // ricostruzione fedele al componente della pagina finale (bundle del sito): link in <p class="truncate">
  const card = document.querySelector('main form')?.closest('div.overflow-hidden') || document.querySelector('main');
  card.innerHTML = `
    <div class="flex flex-1 flex-col overflow-auto p-6 md:p-10">
      <div class="flex flex-col items-center">
        <div class="mb-6 flex items-center justify-center md:mb-11.5"><svg width="170" height="130" viewBox="0 0 170 130"><rect x="10" y="10" width="60" height="100" rx="8" fill="#e7eafd" stroke="#4b5fe0" stroke-width="5"/><rect x="100" y="10" width="60" height="100" rx="8" fill="#e7eafd" stroke="#4b5fe0" stroke-width="5"/></svg></div>
        <h1 class="mb-3 text-center text-2xl font-medium">Il tuo trasferimento è pronto!</h1>
        <p class="mb-4 text-center text-sm text-muted-foreground">Ecco il link di download da condividere:</p>
        <div class="flex h-10 items-center overflow-hidden rounded-lg border border-border bg-white mb-4 w-full">
          <div class="min-w-0 flex-1 truncate px-3 py-2"><p class="truncate text-sm text-foreground">https://www.swisstransfer.com/dl/01a1eaa2-8486-73c4-a0d0-b01058512345</p></div>
          <button type="button" class="flex items-center gap-2 px-3"><span class="grid whitespace-nowrap"><span class="col-start-1 row-start-1">Copia il link</span><span aria-hidden="true" class="col-start-1 row-start-1" style="opacity:0">Link copiato</span></span><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg></button>
        </div>
        <p class="text-center text-muted-foreground">Questo link è valido per 1 giorno e scadrà il giorno <span class="font-medium text-foreground">18 nov 2026</span></p>
      </div>
      <div class="min-h-3 flex-1"></div>
      <a href="/it" class="inline-flex h-12 items-center justify-center rounded-lg bg-primary text-white w-full">Nuovo trasferimento?</a>
    </div>
    <div class="flex w-full flex-shrink-0 items-center justify-between px-6 py-4 md:px-10" style="background:#f4f6fd">
      <div class="flex flex-col"><p class="text-foreground">Scarica l'applicazione mobile</p><div class="flex items-center gap-2"><svg width="20" height="20"><rect width="20" height="20" fill="#23a662"/></svg><p class="font-medium">SwissTransfer</p></div></div>
      <div class="rounded bg-white p-1"><img width="64" height="64" alt="Codice QR SwissTransfer" src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='64' height='64'%3E%3Crect width='64' height='64' fill='%23000'/%3E%3C/svg%3E"></div>
    </div>`;
  card.style.display = 'flex'; card.style.flexDirection = 'column';
  return 'mock';
})()
