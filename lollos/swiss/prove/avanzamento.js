// Usato da `python -m lollos.swisswin --prova`: ricostruisce nel riquadro di SwissTransfer la schermata
// «È in corso un trasferimento» con la struttura del componente del sito (testi spezzati in più nodi come
// fa React: "14" + "%"). La percentuale sale da sola, per vedere la barra di Lollos muoversi.
(() => {
  const card = document.querySelector('main form')?.closest('div.overflow-hidden') || document.querySelector('main');
  card.innerHTML = '';
  const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; for (const k of kids) e.append(k); return e; };
  const t = (s) => document.createTextNode(s);
  const pctSpan = el('span', 'text-2xl', t('14'), t('%'));
  const sizeP = el('p', 'mb-1 text-center text-muted-foreground', t('3 MB'), t(' / '), t('21.5 MB'));
  const speed = el('p', 'text-center text-muted-foreground', t('1,2 MB/s'), t(' · '), t('15 s rimanenti'));
  const screen = el('div', 'flex flex-1 flex-col items-center justify-between p-6 md:p-10',
    el('div', '', el('h2', 'mb-2 text-center text-lg font-semibold', t('È in corso un trasferimento')), sizeP, speed),
    el('div', 'my-6 md:my-7.5', el('div', '', Object.assign(document.createElement('div'), {style: 'width:170px;height:170px;border-radius:40px;background:#e7eafd;display:grid;place-items:center'}))),
    el('h3', 'text-base font-normal mb-4 text-center', t("Stiamo sviluppando l'indipendenza tecnologica in Europa, "), el('mark', '', t('senza scendere a nessun tipo di compromesso')), t(' in termini di ecologia, privacy e valori umani.')),
    el('div', 'mt-auto flex w-full flex-col items-center md:mt-0', el('button', 'w-full h-10', el('span', '', t('Annulla')))));
  screen.children[1].firstChild.firstChild.append(pctSpan);
  card.append(screen);
  let p = 14; setInterval(() => { p = Math.min(100, p + 4); pctSpan.replaceChildren(t(String(p)), t('%')); sizeP.replaceChildren(t((p * 0.215).toFixed(1) + ' MB'), t(' / '), t('21.5 MB')); }, 400);
  return 'mock';
})()
