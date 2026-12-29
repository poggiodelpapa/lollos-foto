# Lollos Foto

Libreria fotografica locale, in stile Google Photos, per le foto sull'hard disk esterno.
Gira tutta sul Mac: nessun account, nessun upload. Serve internet solo per lo sfondo della mappa.

## Avvio

Apri **Lollos Foto** dal launcher o da Spotlight (è in Applicazioni): parte il server e si apre la finestra
dell'app, senza browser. Chiudere la finestra non chiude l'app: resta nel Dock e un clic la riapre. "Esci" (`⌘Q`) ferma
tutto (se c'è un'analisi o un import in corso, prima chiede). I link a siti esterni si aprono nel browser, i file salvati
vanno in Download. "Apri nel browser" è nel menu Vista.

La finestra usa WebKit, il motore web di macOS: Firefox su Mac non permette di creare app a sé. Se il server è già
acceso da `avvia.command`, l'app usa quello e uscendo lo lascia acceso.

L'app è solo un guscio: il programma resta in questa cartella. Se la sposti, cambi il logo o modifichi
`app/avviatore.m`, rilancia `./app/crea-app.sh` per ricrearla. Se non parte, i messaggi sono in `cache/app.log`.

In alternativa, doppio clic su `avvia.command`: server nel Terminale e interfaccia nel browser, su <http://127.0.0.1:8377>
(si chiude con `Ctrl+C`).

La prima volta macOS può chiedere il permesso di accedere alla cartella Documenti e al disco esterno: va concesso. Lo richiede una volta anche
dopo ogni `app/crea-app.sh`, perché per macOS l'app ricreata è un'app nuova.

## Come funziona

| Cosa | Dove |
| --- | --- |
| Foto e video originali | sull'hard disk, in `/Volumes/Lollo/Foto` (si cambia da Impostazioni) |
| Database, miniature, volti, modelli | sul Mac, nella cartella `cache` del progetto (fuori da git) |

- **Gli originali vengono solo letti.** L'app non modifica, sposta o cancella mai i file della libreria.
  "Nascondi" e gli album agiscono solo sul database.
- **Con il disco scollegato** la libreria resta sfogliabile e ricercabile tramite le miniature; per aprire
  gli originali, i video e indicizzare serve il disco.
- **File cancellati o spostati a mano** dal Finder: con il disco collegato l'app se ne accorge da sola
  (all'apertura e quando apri quella foto) e li toglie dalla libreria. Un disco staccato non conta come
  cancellazione: in quel caso le foto restano, con l'anteprima salvata sul Mac.
- **Ad app chiusa non gira nulla**: niente servizi in sottofondo. Si apre quando serve e si chiude con "Esci".
- **Aggiorna la libreria** (in basso a sinistra o in Impostazioni) cerca i file nuovi e li analizza.
  È riprendibile: se lo interrompi riparte da dove era. Un file corrotto non la blocca: exiftool, ffmpeg e sips
  hanno un tempo massimo, e il file che non risponde viene saltato (la data arriva dal nome o dalla cartella).
- **Spazio sul Mac**: le anteprime grandi del visualizzatore (con i video delle Motion Photo) hanno un tetto di
  2 GB, i video adattati per il browser altri 2 GB; oltre, si tolgono quelli aperti meno di recente e si
  ricreano da soli quando servono. Miniature, volti e modelli non hanno tetto.

## Funzioni

- Timeline per giorno con barra degli anni, visualizzatore con zoom, striscia di miniature delle foto vicine,
  video, Motion Photo, panorami da esplorare, presentazione
- Ricerca che capisce la richiesta: luoghi fino a quartieri, stazioni e monumenti ("Tiburtina", "Navona"),
  anni e mesi ("agosto 2025"), persone, tipi ("video 2026") e contenuto ("tramonto al mare"), anche combinati
  ("pizza roma 2025"). Ciò che ha capito lo mostra in alto. Le schede dei risultati sono sempre nello stesso
  ordine, dal più certo al meno certo: categoria, luogo, testo scritto, somiglianza visiva
- Data di ogni foto: quella EXIF; se manca, dal nome del file o dalla cartella `AAAA-MM`. I nomi `PXL_` del Pixel
  hanno l'ora in UTC: diventa l'ora del posto dello scatto (fuso orario ricavato offline dalle coordinate, con i
  dati GeoNames), o del Mac se la foto non ha posizione
- Date in ogni forma: "27 marzo 2025", "27/3/25", "2025-03-27", "marzo 2024", "estate 2023", "natale",
  "ferragosto 2022", "pasqua 2025", "dal 3 al 10 agosto 2025", "da marzo a maggio 2024", "anni 2010",
  "ieri", "mese scorso", "anno scorso"; senza anno valgono per tutti gli anni ("27 marzo", "natale")
- Luoghi: città e quartiere per ogni foto ("Roma – Quartiere Trieste", "Roma – Rione Monti"). I confini dei
  quartieri si scaricano una volta da OpenStreetMap inviando solo il nome della città; l'assegnazione avviene
  sul Mac. Dove OpenStreetMap non ha confini si usa il quartiere più vicino di GeoNames
  I nomi che l'app non conosce (vie, piazze, fermate, locali: "Malatesta", "via del Pigneto") vengono chiesti
  a OpenStreetMap (gratuito, senza chiave; si può spegnere in Impostazioni); al
  servizio viaggia solo il testo cercato, il confronto con le foto avviene sul Mac
- Testo nelle foto (OCR): cartelli, targhe, menu, biglietti e schermate vengono letti con il riconoscimento
  del testo di macOS e diventano cercabili ("Fossoli", "Trenitalia"); il testo letto si vede e si copia dal
  pannello informazioni della foto. Le foto con del testo vengono rilette a tasselli ad alta risoluzione
  (scritte piccole) e i nomi di luogo della libreria aiutano a correggere le letture; se una parola non
  compare identica, la ricerca prova quelle scritte con una lettera di differenza
- Persone: nella pagina di una persona la vista "Volti" mostra ogni volto ritagliato: si sceglie la copertina e
  si tolgono quelli sbagliati. I gruppi fatti solo di volti piccoli o sfocati non vengono creati
- Cartelle fuori dalla home (di serie "Grandi Apparizioni"): indicizzate e visibili da Cartelle e ricerca, ma non
  nella timeline di Foto. Si cambiano in Impostazioni
- Video: comandi propri, uguali nell'app e nel browser (`web/js/player.js`): pausa, posizione, volume (resta quello scelto) e
  schermo intero, sopra la striscia di miniature. A disco scollegato resta il fotogramma, da guardare e ingrandire come una
  foto. Quelli con audio che il browser non legge (Olympus in PCM, alcuni Pixel) vengono adattati sul Mac alla
  prima apertura, senza ricodificare le immagini (al massimo 2 GB). Queste copie si cancellano quando chiudi l'app ("Esci", `Ctrl+C` o
  chiudendo la finestra del Terminale) e comunque al successivo avvio. "Mostra nel Finder" apre la cartella
  dell'originale
- Pannello informazioni: clic su un volto con nome apre la persona, su "Chi è?" chiede il nome; la x piccola
  in alto a destra toglie il volto dalla foto (con conferma). "Aggiungi" (sotto i volti) aggiunge a mano una persona
  che il riconoscimento non ha trovato: si trascina un riquadro sulla foto attorno a lei (i volti già noti restano
  visibili come guida, `Esc` annulla) e si sceglie il nome. Se nel riquadro c'è un volto riconoscibile, viene usato
  anche per riconoscere quella persona nelle altre foto; se no (di spalle, coperta) vale solo per questa foto.
  I volti aggiunti a mano restano anche quando la foto viene rianalizzata, senza doppioni
- "Cose": circa 140 categorie riconosciute automaticamente sul modello di Google Photos (Selfie, Pizza, Gatti,
  Tramonti, Treni, Documenti, Appunti…), cercabili per nome con sinonimi e plurali. Il dizionario è in
  `lollos/vocab.py`: una riga per categoria, si può estendere e poi premere "Aggiorna la libreria"
- Volti raggruppati in persone: dai un nome, unisci gruppi, correggi il singolo volto
- Luoghi (città e paesi ricavati offline dal GPS), mappa con segnaposto e heatmap: un clic su un gruppo avvicina
  la mappa finché le foto si separano; se sono nello stesso punto le elenca nel pannello laterale. Clic su una foto
  (o sulla minimappa nel pannello informazioni): la foto resta selezionata, evidenziata sulla mappa, con una
  scheda che la mostra insieme alle foto scattate lì vicino
- Preferiti, album, vista per cartelle, "In questo giorno", foto simili
- Condividi: seleziona le foto ("Seleziona tutto" in alto o `⌘A` prende tutta la ricerca, la persona o l'album
  mostrati) e premi "Condividi" nella barra di selezione, poi "Crea e invia". Gli originali vengono copiati così come
  sono (con data e posizione dello scatto) in uno zip nella cartella Download del Mac; se interrompi, lo zip a metà
  viene tolto. Si apre poi la finestra "Invia con SwissTransfer": è il sito vero di SwissTransfer, con sopra lo stile
  di Lollos (colori, caratteri, niente sfondi e pubblicità del servizio Pro). Lo zip si aggiunge da solo
  al modulo; l'invio parte solo premendo "Trasferisci". Controlli anti-bot, codice via email e condizioni d'uso restano quelli del sito: la prima volta
  vanno accettate le condizioni, poi restano salvate sul Mac (`cache/swisstransfer`). Appena la pagina mostra
  il link, la finestra si chiude con una dissolvenza e Lollos mostra il link con il logo
  (`web/img/logo.png`, lo stesso dell'app; le misure piccole `logo-32/64/180/256/512.png` sono ricavate da lì) e il
  pulsante "Copia". Lì "Sposta lo zip nel Cestino" toglie lo zip da Download (è già su SwissTransfer; dal Cestino si
  recupera). I link restano in Impostazioni → Condivisioni con la scadenza; quelli scaduti stanno sotto "Mostra
  scaduti". Oltre i 50 GB (il limite di SwissTransfer per invio) Lollos avvisa prima e crea solo lo zip.
  Se il sito cambia aspetto si perde solo il ritocco grafico (`lollos/swiss/theme.css`). Per controllare che tutto
  funzioni ancora: `.venv/bin/python -m lollos.swisswin --prova` (circa 15 secondi, non invia nulla: apre il sito,
  controlla modulo e colori, aggiunge uno zip di prova, poi prova barra di caricamento e pagina finale sulle ricostruzioni in `lollos/swiss/prove/`;
  con `--immagini <cartella>` salva un'immagine per passo)
- Pile: RAW+JPG, originale+modificata e scatti COVER/ORIGINAL del Pixel compaiono come un solo elemento.
  Nel visualizzatore, in alto sopra la foto, un selettore passa da una versione all'altra con nomi chiari
  ("Originale", "Modificata", "RAW", "Lunga esposizione", "Senza effetto"; se due coincidono si aggiunge il
  formato, es. "Modificata · PNG"). Zoom, Modifica, Mostra nel Finder e informazioni seguono la versione scelta
- Duplicati identici e scatti quasi identici (solo segnalati, mai cancellati)
- Editor: ritaglio, rotazione, luminosità/contrasto/saturazione; salva una copia in Download, mai sull'originale
- Import guidato dal telefono Android o da una cartella
- Copia di sicurezza del database (ultime 2, in `cache/backups`): fatta solo quando apri l'app e qualcosa è cambiato
- Cartelle escluse dall'indicizzazione (Impostazioni → Cartelle escluse)

Mappa: all'ultimo livello di zoom ingrandisce i riquadri del livello 18 (quelli del 19 OpenStreetMap li disegna solo
su richiesta e spesso tardano); un riquadro che non arriva viene richiesto di nuovo da solo, e nel frattempo resta
quello del livello precedente.

Tasti nel visualizzatore: `←` `→` naviga, `F` preferito, `I` informazioni, `Spazio` presentazione a schermo intero (`Esc` la termina), `P` panorama, `Esc` chiude.
Con un video aperto: `Spazio` pausa e riprende, `M` toglie l'audio, `Shift+←` `Shift+→` salta di 5 secondi, doppio clic schermo
intero (`Esc` ne esce).
Panorami: "Panorama" in alto apre la foto come una scena da girare (trascina o frecce; rotella, pizzico, `+` e `-` per lo
zoom; `Esc` torna alla foto). Dove la foto non arriva ci sono i suoi colori sfocati (`web/js/pano.js`). I file con i dati GPano
(Pixel 7a) dicono quanti gradi coprono; per gli altri (Pixel 9a, Redmi) l'ampiezza è stimata: il lato corto vale 59°,
e se il telefono era inclinato le linee dritte possono restare un po' curve.
Clic sulla data in alto (o nel pannello informazioni) porta a quel giorno nella timeline.
Nel pannello informazioni, "Mostra indirizzo" chiede a OpenStreetMap il nome del posto e l'indirizzo
("Porsche Museum, Stoccarda — Porscheplatz 5, 70435 Stoccarda"): è l'unico caso in cui le coordinate di una foto
lasciano il Mac, solo per quella foto e solo quando premi il pulsante. Il risultato resta salvato. Chiudendo, la foto
torna nella sua miniatura. Su schermo touch: pizzico e doppio tocco per lo zoom, scorrimento laterale per
cambiare foto, trascinamento verso il basso per tornare all'elenco.
Nella griglia: `/` per cercare, `Shift+clic` per selezionare un intervallo, `⌘A` per selezionare tutto.

## Import dal telefono

Pagina **Importa**. Due strade:

1. **Telefono Android via USB** (adb): attiva una volta il Debug USB sul telefono, collegalo, autorizza.
   L'app elenca le foto, le confronta con la libreria e mostra un piano mese per mese.
2. **Da una cartella**: scheda SD, cartella copiata con OpenMTP, archivio scompattato.

Regole dell'import: copia solo ciò che manca, nelle cartelle `AAAA/AAAA-MM/`; non sovrascrive mai
(se un nome è già usato da un file diverso salva come `nome (2).jpg`); non cancella nulla dal telefono;
ogni file passa da una cartella di appoggio (`.import-lollos`) ed entra in libreria solo se dimensione e
impronta MD5 coincidono con l'originale (calcolata dal telefono stesso); altrimenti si riprova una volta e poi
il file viene lasciato fuori e segnalato.

## Cosa non fa (per scelta)

- Non elimina né rinomina file: per cancellare qualcosa si usa il Finder.
- Non fa cast su TV: il server risponde solo a questo Mac (`127.0.0.1`), non alla rete di casa.

## Requisiti

macOS con Python 3.14 di Homebrew (con `pywebview` per la finestra di SwissTransfer, in `requirements.txt`), `exiftool` e `ffmpeg` (`brew install exiftool ffmpeg`), `adb` per l'import via USB
(`brew install android-platform-tools`). I modelli (1,7 GB) si scaricano da soli al primo avvio e vengono
controllati (dimensione e impronta sha256 pubblicate): un download interrotto o rovinato viene scartato e si
riprova all'avvio successivo.

Modelli usati, tutti in locale: SigLIP2 ViT-B/16 multilingue per la ricerca (lo stesso che Immich propone
per le lingue diverse dall'inglese), SCRFD + ArcFace (buffalo_l, licenza per uso non commerciale) per i volti,
il riconoscimento del testo di macOS (Vision) per l'OCR. I volti girano su CoreML (GPU e Neural Engine del Mac: 2-6 volte
più veloci, risultati identici); il modello di ricerca passa a CoreML solo oltre 3000 foto da analizzare, perché
prepararlo richiede circa 3 minuti (misure in `lollos/ml.py`). Se CoreML non è disponibile si usa la CPU. In `lollos/ml.py` la riga `CLIP_MODEL` sceglie il
modello di ricerca: la versione grande (ViT-L/16, 3,6 GB) è un po' più precisa ma su un Mac con 8 GB richiede
ore per rianalizzare la libreria e 2,3 GB di memoria a ogni ricerca. Dati dei luoghi: GeoNames (CC BY 4.0). Mappa: © OpenStreetMap.

## Struttura del codice

```
lollos/      backend Python (FastAPI + SQLite)
  scanner.py   scansione, EXIF, date, pile          media.py     miniature, anteprime, RAW, video
  geo.py       coordinate -> città (offline)        ml.py        modelli ONNX: ricerca e volti
  people.py    raggruppamento dei volti             search.py    indice dei vettori in memoria
  query.py     interpreta la ricerca                gazetteer.py punti d'interesse vicini alle foto
  vocab.py     dizionario delle categorie           tags.py      assegna le categorie alle foto
  jobs.py      indicizzazione in background         importer.py  import da telefono/cartella
  ocr.py       testo scritto nelle foto (Vision)    dates.py     date scritte nella ricerca
  maps.py      luoghi da OpenStreetMap              districts.py confini dei quartieri (OpenStreetMap)
  share.py     zip da condividere, link salvati     swisswin.py  finestra di SwissTransfer (pywebview)
  swissprova.py prova automatica della finestra     swiss/       stile, script e ricostruzioni per la prova
  cache.py     tetti di spazio di anteprime e video server.py    API e server web
app/         finestra di Lollos Foto.app (Objective-C, WebKit) e script che la crea
web/         interfaccia (JavaScript puro, nessuna build): core, grid, viewer, player, pano, editor, views, app
```

Da riga di comando: `.venv/bin/python -m lollos index` indicizza senza aprire l'interfaccia.

Il progetto è sotto git, solo in locale (nessun server remoto): `git log` mostra le modifiche, `git diff` quelle
non ancora salvate.
