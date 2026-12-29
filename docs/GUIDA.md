# Guida a Lollos Foto

Tutti i dettagli su come si usa e come funziona. Per una panoramica veloce c'è il [README](../README.it.md).

[English version](GUIDE.md)

## Indice

**Usarla**

- [Avvio e chiusura](#avvio-e-chiusura): [l'app](#lapp) · [nel browser](#nel-browser) · [permessi di macOS](#permessi-di-macos) · [ricreare l'app](#ricreare-lapp) · [lingua](#lingua)
- [Sfogliare](#sfogliare): [timeline e griglia](#timeline-e-griglia) · [data delle foto](#data-delle-foto) · [pile e duplicati](#pile-e-duplicati)
- [Visualizzatore](#visualizzatore): [tasti](#tasti) · [pannello informazioni](#pannello-informazioni) · [video](#video) · [Motion Photo](#motion-photo) · [panorami](#panorami) · [editor](#editor)
- [Ricerca](#ricerca): [date](#date-nella-ricerca) · [luoghi](#luoghi-nella-ricerca) · [testo nelle foto](#testo-nelle-foto) · [cose](#cose)
- [Persone](#persone): [aggiungere chi manca](#aggiungere-chi-manca)
- [Luoghi e mappa](#luoghi-e-mappa): [quartieri](#quartieri) · [mappa](#mappa) · [indirizzo di una foto](#indirizzo-di-una-foto)
- [Condividere](#condividere)
- [Importare](#importare)

**Capirla**

- [Dove stanno i dati](#dove-stanno-i-dati): [disco scollegato](#disco-scollegato) · [file cancellati o spostati](#file-cancellati-o-spostati) · [spazio sul Mac](#spazio-sul-mac) · [copia di sicurezza](#copia-di-sicurezza)
- [Aggiornare la libreria](#aggiornare-la-libreria): [cartelle escluse e fuori dalla home](#cartelle-escluse-e-fuori-dalla-home)
- [Cosa esce dal Mac](#cosa-esce-dal-mac)
- [Cosa non fa (per scelta)](#cosa-non-fa-per-scelta)

**Metterci mano**

- [Requisiti](#requisiti)
- [Modelli e prestazioni](#modelli-e-prestazioni)
- [Struttura del codice](#struttura-del-codice)
- [Comandi e prove](#comandi-e-prove)

---

## Avvio e chiusura

### L'app

Apri **Lollos Foto** dal launcher o da Spotlight (è in Applicazioni): parte il server e si apre la finestra dell'app, senza browser.

- Chiudere la finestra non chiude l'app: resta nel Dock e un clic la riapre.
- "Esci" (`⌘Q`) ferma tutto. Se c'è un'analisi o un import in corso, prima chiede.
- I link a siti esterni si aprono nel browser, i file salvati vanno in Download. "Apri nel browser" è nel menu Vista.
- Ad app chiusa non gira nulla: niente servizi in sottofondo.

La finestra usa WebKit, il motore web di macOS: Firefox su Mac non permette di creare app a sé. Se il server è già acceso da
`avvia.command`, l'app usa quello e uscendo lo lascia acceso.

### Nel browser

Doppio clic su `avvia.command`: server nel Terminale e interfaccia nel browser, su <http://127.0.0.1:8377>. Si chiude con `Ctrl+C`.

### Permessi di macOS

La prima volta macOS può chiedere il permesso di accedere alla cartella Documenti e al disco esterno: va concesso. Lo richiede una
volta anche dopo ogni `app/crea-app.sh`, perché per macOS l'app ricreata è un'app nuova.

### Ricreare l'app

L'app è solo un guscio: il programma resta nella cartella del progetto. Se la sposti, cambi il logo o modifichi `app/avviatore.m`,
rilancia `./app/crea-app.sh`. Se l'app non parte, i messaggi sono in `cache/app.log`.

### Lingua

Italiano o inglese: la prima delle due nell'elenco delle lingue del Mac, l'inglese se non c'è nessuna delle due. Si può scegliere a mano in
Impostazioni → Lingua. Cambiano l'interfaccia, i nomi dei luoghi, le categorie e le parole che la ricerca capisce. I nomi dei quartieri si
aggiornano al successivo "Aggiorna la libreria", i menu dell'app per Mac quando la riapri.

<sub>[↑ Indice](#indice)</sub>

## Sfogliare

### Timeline e griglia

- **Foto**: timeline per giorno, con la barra degli anni a destra.
- **Esplora, Preferiti, Album, Cartelle**: oltre a "In questo giorno" e alle foto simili a quella aperta.
- Un clic sulla data, in alto nel visualizzatore o nel pannello informazioni, porta a quel giorno nella timeline.
- Chiudendo una foto, torna nella sua miniatura.

### Data delle foto

Vale quella EXIF; se manca, si ricava dal nome del file o dalla cartella `AAAA-MM`. I nomi `PXL_` del Pixel hanno l'ora in UTC:
diventa l'ora del posto dello scatto (fuso orario ricavato offline dalle coordinate, con i dati GeoNames), o quella del Mac se la
foto non ha posizione.

### Pile e duplicati

RAW+JPG, originale+modificata e scatti COVER/ORIGINAL del Pixel compaiono come un solo elemento. Nel visualizzatore, in alto sopra
la foto, un selettore passa da una versione all'altra con nomi chiari: "Originale", "Modificata", "RAW", "Lunga esposizione", "Senza
effetto"; se due coincidono si aggiunge il formato, per esempio "Modificata · PNG". Zoom, Modifica, Mostra nel Finder e informazioni
seguono la versione scelta.

La pagina **Duplicati** elenca i file identici e gli scatti quasi identici: solo segnalati, mai cancellati.

<sub>[↑ Indice](#indice)</sub>

## Visualizzatore

Foto a tutto schermo con zoom e striscia delle miniature vicine. I comandi spariscono dopo un attimo e tornano muovendo il mouse.
"Mostra nel Finder" apre la cartella dell'originale.

### Tasti

| Dove | Tasto | Cosa fa |
| --- | --- | --- |
| Foto | `←` `→` | foto precedente e successiva |
| | `F` | preferito |
| | `I` | pannello informazioni |
| | `Spazio` | presentazione a schermo intero (`Esc` la termina) |
| | `P` | [panorama](#panorami) |
| | `Esc` | chiude |
| Video | `Spazio` | pausa e riprende |
| | `M` | toglie l'audio |
| | `Shift+←` `Shift+→` | salta di 5 secondi |
| | doppio clic | schermo intero (`Esc` ne esce) |
| Griglia | `/` | cerca |
| | `Shift+clic` | seleziona un intervallo |
| | `⌘A` | seleziona tutto |

Su schermo touch: pizzico e doppio tocco per lo zoom, scorrimento laterale per cambiare foto, trascinamento verso il basso per
tornare all'elenco.

### Pannello informazioni

Data, file, posto con minimappa, persone, categorie e testo letto nella foto (si può copiare). Un clic su un volto con nome apre la
persona, su "Chi è?" chiede il nome; la x piccola in alto a destra toglie il volto dalla foto, con conferma.

### Video

I comandi sono di Lollos, uguali nell'app e nel browser (`web/js/player.js`): pausa, posizione, volume e schermo intero, sopra la
striscia di miniature. Il volume scelto resta. A disco scollegato si vede il fotogramma, da guardare e ingrandire come una foto.

Quelli con audio che il browser non legge (Olympus in PCM, alcuni Pixel) vengono adattati sul Mac alla prima apertura, senza
ricodificare le immagini. Le copie occupano al massimo 2 GB e si cancellano quando chiudi l'app ("Esci", `Ctrl+C` o chiudendo la
finestra del Terminale) e comunque al successivo avvio.

### Motion Photo

"Motion" in alto fa partire il video incorporato nella foto. Un clic, `Esc` o di nuovo "Motion" tornano alla foto.

### Panorami

"Panorama" in alto apre la foto come una scena da girare: trascina o usa le frecce; rotella, pizzico, `+` e `-` per lo zoom; `Esc`
torna alla foto. Dove la foto non arriva ci sono i suoi colori sfocati (`web/js/pano.js`).

I file con i dati GPano (Pixel 7a) dicono quanti gradi coprono. Per gli altri (Pixel 9a, Redmi) l'ampiezza è stimata: il lato corto
vale 59°, e se il telefono era inclinato le linee dritte possono restare un po' curve.

### Editor

Ritaglio, rotazione, luminosità, contrasto e saturazione. Salva una copia in Download, mai sull'originale.

<sub>[↑ Indice](#indice)</sub>

## Ricerca

Capisce la richiesta, anche combinata ("pizza roma 2025"), e mostra in alto quello che ha capito:

| Cosa | Esempi |
| --- | --- |
| Luoghi, fino a quartieri, stazioni e monumenti | "Tiburtina", "Navona" |
| Date | "agosto 2025", "natale", "dal 3 al 10 agosto 2025" |
| Persone | i nomi che hai dato ai volti |
| Tipi | "video 2026" |
| Contenuto | "tramonto al mare" |
| Testo scritto nella foto | "Rivoli", "Trenitalia" |

Le schede dei risultati sono sempre nello stesso ordine, dal più certo al meno certo: categoria, luogo, testo scritto, somiglianza
visiva.

### Date nella ricerca

Vale ogni forma: "27 marzo 2025", "27/3/25", "2025-03-27", "marzo 2024", "estate 2023", "estate scorsa", "natale", "ferragosto 2022", "pasqua 2025",
"dal 3 al 10 agosto 2025", "da marzo a maggio 2024", "anni 2010", "ieri", "mese scorso", "anno scorso". Senza anno valgono per tutti
gli anni ("27 marzo", "natale").

### Luoghi nella ricerca

Città, regioni e paesi si possono scrivere in tutte e due le lingue ("Roma" e "Rome"). I nomi che l'app non conosce (vie, piazze, fermate, locali: "Garibaldi", "via Toledo") vengono chiesti a OpenStreetMap,
gratuito e senza chiave. Al servizio viaggia il testo cercato, con i paesi presenti in libreria; il confronto con le foto avviene sul
Mac. Si può spegnere in Impostazioni.

### Testo nelle foto

Cartelli, targhe, menu, biglietti e schermate vengono letti con il riconoscimento del testo di macOS e diventano cercabili. Le foto
con del testo vengono rilette a tasselli ad alta risoluzione, per le scritte piccole, e i nomi di luogo della libreria aiutano a
correggere le letture. Se una parola non compare identica, la ricerca prova quelle scritte con una lettera di differenza.

### Cose

Circa 140 categorie riconosciute automaticamente sul modello di Google Photos (Selfie, Pizza, Gatti, Tramonti, Treni, Documenti,
Appunti…), cercabili per nome con sinonimi e plurali. Il dizionario è in `lollos/vocab.py`, una riga per categoria: si può estendere
e poi premere "Aggiorna la libreria".

<sub>[↑ Indice](#indice)</sub>

## Persone

I volti vengono raggruppati in persone: dai un nome, unisci i gruppi, correggi il singolo volto. Nella pagina di una persona la vista
"Volti" mostra ogni volto ritagliato: si sceglie la copertina e si tolgono quelli sbagliati. I gruppi fatti solo di volti piccoli o
sfocati non vengono creati.

### Aggiungere chi manca

"Aggiungi", sotto i volti nel pannello informazioni, aggiunge a mano una persona che il riconoscimento non ha trovato:

1. trascina un riquadro sulla foto attorno alla persona (i volti già noti restano visibili come guida, `Esc` annulla);
2. scegli il nome.

Se nel riquadro c'è un volto riconoscibile, serve anche a riconoscere quella persona nelle altre foto; se no (di spalle, coperta)
vale solo per questa foto. I volti aggiunti a mano restano anche quando la foto viene rianalizzata, senza doppioni.

<sub>[↑ Indice](#indice)</sub>

## Luoghi e mappa

Città e paesi sono ricavati offline dal GPS delle foto.

### Quartieri

Ogni foto ha città e quartiere ("Roma – Rione Trastevere", "Roma – Rione Monti"). I confini si scaricano una volta da OpenStreetMap
inviando solo i nomi della città e del paese; l'assegnazione avviene sul Mac. Dove OpenStreetMap non ha confini si usa il quartiere più
vicino di GeoNames.

### Mappa

Segnaposto o heatmap. Un clic su un gruppo avvicina la mappa finché le foto si separano; se sono nello stesso punto le elenca nel
pannello laterale. Un clic su una foto, o sulla minimappa nel pannello informazioni, la seleziona e la evidenzia sulla mappa, con una
scheda che la mostra insieme alle foto scattate lì vicino.

All'ultimo livello di zoom la mappa ingrandisce i riquadri del livello 18: quelli del 19 OpenStreetMap li disegna solo su richiesta e
spesso tardano. Un riquadro che non arriva viene richiesto di nuovo da solo, e nel frattempo resta quello del livello precedente.

### Indirizzo di una foto

"Mostra indirizzo", nel pannello informazioni, chiede a OpenStreetMap il nome del posto e l'indirizzo ("Museo Egizio, Torino —
Via Accademia delle Scienze 6, 10123 Torino"). Invia le coordinate di quella foto, e solo quando premi il pulsante. Il risultato resta salvato.

<sub>[↑ Indice](#indice)</sub>

## Condividere

1. **Seleziona** le foto. "Seleziona tutto" in alto o `⌘A` prende tutta la ricerca, la persona o l'album mostrati.
2. Premi **Condividi** nella barra di selezione, poi **Crea e invia**. Gli originali vengono copiati così come sono, con data e
   posizione dello scatto, in uno zip nella cartella Download. Se interrompi, lo zip a metà viene tolto.
3. Si apre la finestra **Invia con SwissTransfer** con lo zip già aggiunto. L'invio parte solo premendo "Trasferisci".
4. Appena la pagina mostra il link, la finestra si chiude e Lollos lo mostra con il pulsante **Copia**. Lì "Sposta lo zip nel Cestino"
   toglie lo zip da Download: è già su SwissTransfer, e dal Cestino si recupera.

I link restano in Impostazioni → Condivisioni con la scadenza; quelli scaduti stanno sotto "Mostra scaduti". Oltre i 50 GB, il limite
di SwissTransfer per invio, Lollos avvisa prima e crea solo lo zip.

La finestra è il sito vero di SwissTransfer, senza modifiche all'aspetto. Controlli anti-bot, codice via email e condizioni d'uso restano
quelli del sito: le condizioni vanno accettate la prima volta, poi restano salvate sul Mac (`cache/swisstransfer`). Per controllare che
la finestra vada ancora d'accordo con il sito c'è una [prova automatica](#comandi-e-prove).

Chi vuole può aggiungere un ritocco suo, come con un'estensione del browser: i file `theme.css` e `theme.js` in `cache/swiss`, se ci
sono, si caricano sopra la pagina.

<sub>[↑ Indice](#indice)</sub>

## Importare

Pagina **Importa**. Due strade:

1. **Telefono Android via USB** (adb): attiva una volta il Debug USB sul telefono, collegalo, autorizza. L'app elenca le foto, le
   confronta con la libreria e mostra un piano mese per mese.
2. **Da una cartella**: scheda SD, cartella copiata con OpenMTP, archivio scompattato.

Le regole:

- copia solo ciò che manca, nelle cartelle `AAAA/AAAA-MM/`;
- non sovrascrive mai: se un nome è già usato da un file diverso, salva come `nome (2).jpg`;
- non cancella nulla dal telefono;
- ogni file passa da una cartella di appoggio (`.import-lollos`) ed entra in libreria solo se dimensione e impronta MD5 coincidono con
  l'originale (calcolata dal telefono stesso). Altrimenti si riprova una volta, poi il file viene lasciato fuori e segnalato.

<sub>[↑ Indice](#indice)</sub>

---

## Dove stanno i dati

| Cosa | Dove |
| --- | --- |
| Foto e video originali | sull'hard disk, nella cartella scelta in Impostazioni |
| Database, miniature, volti, modelli | sul Mac, nella cartella `cache` del progetto (fuori da git) |

**Gli originali vengono solo letti.** L'app non modifica, sposta o cancella mai i file della libreria. "Nascondi" e gli album agiscono
solo sul database.

### Disco scollegato

La libreria resta sfogliabile e ricercabile tramite le miniature. Per aprire gli originali, i video e indicizzare serve il disco.

### File cancellati o spostati

Se li cancelli o sposti dal Finder, con il disco collegato l'app se ne accorge da sola (all'apertura e quando apri quella foto) e li
toglie dalla libreria. Un disco staccato non conta come cancellazione: in quel caso le foto restano, con l'anteprima salvata sul Mac.

### Spazio sul Mac

| Cosa | Tetto |
| --- | --- |
| Anteprime grandi del visualizzatore e video delle Motion Photo | 2 GB |
| Video adattati per il browser | 2 GB, svuotati alla chiusura |
| Miniature, volti, modelli | nessuno |

Oltre il tetto si tolgono i file aperti meno di recente, che si ricreano da soli quando servono.

### Copia di sicurezza

Le ultime 2 copie del database stanno in `cache/backups`. Si fanno solo quando apri l'app e qualcosa è cambiato.

<sub>[↑ Indice](#indice)</sub>

## Aggiornare la libreria

"Aggiorna la libreria" (in basso a sinistra o in Impostazioni) cerca i file nuovi e li analizza. È riprendibile: se lo interrompi
riparte da dove era. Un file corrotto non lo blocca: exiftool, ffmpeg e sips hanno un tempo massimo, e il file che non risponde viene
saltato (la data arriva dal nome o dalla cartella).

### Cartelle escluse e fuori dalla home

- **Escluse** (Impostazioni → Cartelle escluse): non vengono indicizzate.
- **Fuori dalla home** (Impostazioni → Cartelle fuori dalla home): indicizzate e visibili da Cartelle e ricerca, ma
  non nella timeline di Foto.

<sub>[↑ Indice](#indice)</sub>

## Cosa esce dal Mac

Le foto non escono mai, tranne quelle che decidi di [condividere](#condividere). Il resto è questo:

| Quando | A chi | Cosa viaggia |
| --- | --- | --- |
| Primo avvio | Hugging Face, GeoNames | niente di tuo: scarica modelli e dati dei luoghi |
| Aggiornando la libreria | GeoNames, OpenStreetMap | quali paesi e quali città compaiono nelle foto |
| Guardando la mappa o la minimappa di una foto | OpenStreetMap | la zona inquadrata |
| Cercando un luogo che l'app non conosce | OpenStreetMap | il testo cercato e i paesi presenti in libreria |
| Premendo "Mostra indirizzo" | OpenStreetMap | le coordinate di quella foto |
| Condividendo | SwissTransfer | lo zip che hai creato |

La ricerca dei luoghi sconosciuti e "Mostra indirizzo" si spengono insieme in Impostazioni.

<sub>[↑ Indice](#indice)</sub>

## Cosa non fa (per scelta)

- Non elimina né rinomina file: per cancellare qualcosa si usa il Finder.
- Non fa cast su TV: il server risponde solo a questo Mac (`127.0.0.1`), non alla rete di casa.

<sub>[↑ Indice](#indice)</sub>

---

## Requisiti

- macOS con Python 3.14 di Homebrew. Le librerie Python, compreso `pywebview` per la finestra di SwissTransfer, sono in
  `requirements.txt`: le installa `avvia.command`.
- `exiftool` e `ffmpeg`: `brew install exiftool ffmpeg`
- `adb`, solo per l'import via USB: `brew install android-platform-tools`

I modelli (1,7 GB) si scaricano da soli al primo avvio e vengono controllati (dimensione e impronta sha256 pubblicate): un download
interrotto o rovinato viene scartato e si riprova all'avvio successivo.

<sub>[↑ Indice](#indice)</sub>

## Modelli e prestazioni

| A cosa serve | Modello |
| --- | --- |
| Ricerca per contenuto e categorie | SigLIP2 ViT-B/16 multilingue, lo stesso che Immich propone per le lingue diverse dall'inglese |
| Volti | SCRFD + ArcFace (buffalo_l, licenza per uso non commerciale) |
| Testo nelle foto | il riconoscimento del testo di macOS (Vision) |

Girano tutti in locale. I volti usano CoreML (GPU e Neural Engine del Mac: 2-6 volte più veloci su un M2, risultati identici). Il modello di
ricerca passa a CoreML solo oltre 3000 foto da analizzare, perché prepararlo richiede circa 3 minuti (misure in `lollos/ml.py`). Se
CoreML non è disponibile si usa la CPU.

In `lollos/ml.py` la riga `CLIP_MODEL` sceglie il modello di ricerca. La versione grande (ViT-L/16, 3,6 GB) è un po' più precisa, ma su
un Mac con 8 GB richiede ore per rianalizzare la libreria e 2,3 GB di memoria a ogni ricerca.

Dati dei luoghi: GeoNames (CC BY 4.0). Mappa: © OpenStreetMap. Le licenze sono in [THIRD_PARTY.md](../THIRD_PARTY.md).

<sub>[↑ Indice](#indice)</sub>

## Struttura del codice

| Cartella | Cosa contiene |
| --- | --- |
| `lollos/` | backend Python (FastAPI + SQLite) |
| `app/` | finestra di Lollos Foto.app (Objective-C, WebKit) e script che la crea |
| `web/` | interfaccia in JavaScript puro, nessuna build: core, grid, viewer, player, pano, editor, views, app, i18n |
| `tests/` | test su date, categorie e traduzioni |
| `docs/` | le guide e le immagini dei README |

Dentro `lollos/`:

| File | Cosa fa |
| --- | --- |
| `server.py` | API e server web |
| `scanner.py` | scansione, EXIF, date, pile |
| `jobs.py` | indicizzazione in background |
| `media.py` | miniature, anteprime, RAW, video |
| `cache.py` | tetti di spazio di anteprime e video |
| `ml.py` | modelli ONNX: ricerca e volti |
| `people.py` | raggruppamento dei volti |
| `ocr.py` | testo scritto nelle foto (Vision) |
| `query.py` | interpreta la ricerca |
| `dates.py` | date scritte nella ricerca, nelle due lingue |
| `search.py` | indice dei vettori in memoria |
| `vocab.py`, `tags.py` | dizionario delle categorie, e loro assegnazione alle foto |
| `geo.py` | dalle coordinate alla città, offline |
| `gazetteer.py` | punti d'interesse vicini alle foto |
| `maps.py`, `districts.py` | luoghi e confini dei quartieri da OpenStreetMap |
| `importer.py` | import da telefono o cartella |
| `share.py` | zip da condividere, link salvati |
| `swisswin.py`, `swiss/` | finestra di SwissTransfer (pywebview), con lo script che legge il link e la pagina per la prova |
| `swissprova.py` | prova automatica di quella finestra |
| `i18n.py`, `en.py` | lingua dell'app, e testi del server in inglese |

I testi nel codice sono in italiano; quelli inglesi stanno in `lollos/en.py` (server) e `web/js/en.js` (interfaccia).

Il logo è `web/img/logo.png`, lo stesso dell'app; le misure piccole `logo-32/64/180/256/512.png` sono ricavate da lì.

<sub>[↑ Indice](#indice)</sub>

## Comandi e prove

Indicizzare senza aprire l'interfaccia:

```bash
.venv/bin/python -m lollos index
```

Lanciare i test (date nelle due lingue, categorie, nessun testo senza traduzione):

```bash
.venv/bin/python -m unittest discover tests
```

Controllare che la finestra di SwissTransfer funzioni ancora (circa 10 secondi, non invia nulla):

```bash
.venv/bin/python -m lollos.swisswin --prova
```

Apre il sito, controlla il modulo, aggiunge uno zip di prova, poi prova a leggere il link sulla ricostruzione della pagina finale in
`lollos/swiss/prove/`. Con `--immagini <cartella>` salva un'immagine per passo.

<sub>[↑ Indice](#indice)</sub>
