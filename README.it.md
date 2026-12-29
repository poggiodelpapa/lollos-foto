<p><img src="docs/img/it/banner.webp" width="100%" alt="Lollos Foto: le tue foto, sul tuo disco e sul tuo Mac"></p>

<p>
  <img src="https://img.shields.io/badge/macOS-12.3%2B-4b5fe0?style=flat-square&logo=apple&logoColor=white" alt="macOS 12.3 o successivo">
  <img src="https://img.shields.io/badge/Python-3.14-4b5fe0?style=flat-square&logo=python&logoColor=white" alt="Python 3.14">
  <img src="https://img.shields.io/badge/frontend-JavaScript%20puro-4b5fe0?style=flat-square" alt="Interfaccia in JavaScript puro">
  <img src="https://img.shields.io/badge/licenza-MIT-4b5fe0?style=flat-square" alt="Licenza MIT">
</p>

[English](README.md) · **Italiano**

Una libreria fotografica per macOS nello stile di Google Foto, per le foto che stanno su un hard disk esterno. Ricerca, volti, luoghi e
lettura del testo girano tutti sul Mac: nessun account, nessun caricamento.

La uso con la mia libreria di circa 18.000 foto e video. L'app è in italiano e in inglese, e segue la lingua del Mac.

**[Cosa fa](#cosa-fa)** · **[Ma perché?](#ma-perché)** · **[Come funziona](#come-funziona)** · **[Scelte di progetto](#scelte-di-progetto)** · **[Provala](#provala)** · **[Guida completa](docs/GUIDA.md)**

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/it/timeline-dark.webp">
  <img src="docs/img/it/timeline-light.webp" width="100%" alt="La timeline: foto divise per giorno, con città e quartiere">
</picture>
</p>

## Cosa fa

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/it/search-map-dark.webp">
  <img src="docs/img/it/search-map-light.webp" width="100%" alt="A sinistra: ricerca delle montagne di settembre 2026. A destra: le foto raggruppate sulla mappa d'Europa">
</picture>
</p>

- **Ricerca a parole tue.** Luoghi, date, persone, oggetti e testo scritto nella foto, anche insieme: *pizza roma 2025*, *tramonto al
  mare*, *dal 3 al 10 agosto*. Mostra cosa ha capito, così puoi correggerla.
- **Luoghi.** Città e quartiere per ogni foto, una mappa con i gruppi e la heatmap, e le foto scattate lì vicino.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/it/video-info-dark.webp">
  <img src="docs/img/it/video-info-light.webp" width="100%" alt="A sinistra: un video in riproduzione. A destra: una foto con il pannello delle informazioni">
</picture>
</p>

- **Un solo visualizzatore.** Foto, RAW, video, Motion Photo e panorami in cui guardarsi intorno.
- **Cosa c'è in una foto.** Data, luogo, persone, categorie e testo letto nell'immagine, accanto alla foto.
- **Persone.** I volti si raggruppano da soli. Tu dai i nomi, unisci i gruppi e disegni un riquadro attorno a chi manca.
- **Ordine.** RAW e JPG come un solo elemento, duplicati segnalati ma mai cancellati, circa 140 categorie automatiche.
- **Dentro e fuori.** Importa da un telefono Android o da una cartella, copiando solo ciò che manca. Condivide gli originali in uno zip,
  con un link.

<sub>Le schermate mostrano una libreria di prova: i paesaggi sono disegnati al computer, non sono foto vere.</sub>

## Ma perché?

Le foto che raccontano la mia vita stanno su un hard disk che posso portare con me. Volevo uno strumento altrettanto portatile: aprirlo
quando ne ho voglia, trovare la foto che ho in mente, mettere un po' d'ordine, chiuderlo.

Buoni strumenti esistono, dai server da tenere in casa come [Immich](https://immich.app) ai gestori di foto per Mac. Ma un server è fatto
per restare acceso, con il suo archivio sempre collegato. E il resto non l'ho mai trovato tutto insieme: una ricerca che capisce luogo,
data e soggetto in una frase sola, l'import dal telefono con ogni copia verificata, una libreria utile anche quando il disco è in un
cassetto.

I miei ricordi stanno in una tasca. Doveva starci anche lo strumento per ritrovarli, quindi me lo sono costruito.

## Come funziona

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/it/schema-dark.svg">
  <img src="docs/img/it/schema-light.svg" width="100%" alt="Schema: le foto passano dal telefono o dalla scheda SD all'hard disk esterno; il Mac le legge, analizza date, luoghi, volti, testo e contenuto, e tiene una cache locale che Lollos Foto usa. Originali e video si aprono dal disco quando è collegato">
</picture>
</p>

- **Backend:** Python, FastAPI e SQLite, con ricerca a testo pieno per le scritte trovate nelle foto. Risponde solo a `127.0.0.1`.
- **Modelli:** SigLIP2 per la ricerca, SCRFD e ArcFace per i volti, tutti con ONNX Runtime; Vision di Apple per il testo.
- **Interfaccia:** moduli JavaScript semplici, senza framework né compilazione. La vista dei panorami è scritta direttamente in WebGL.
- **App:** un piccolo guscio in Objective-C attorno a WebKit, che avvia e ferma il server.

## Scelte di progetto

**Gli originali non si toccano.** L'app li legge soltanto: album, nomi e foto nascoste stanno nel suo database. L'unica cosa che scrive sul
disco sono i file nuovi durante un import. Ognuno passa da una cartella di appoggio ed entra in libreria solo se dimensione e MD5
coincidono con l'originale; per un telefono, l'impronta la calcola il telefono stesso.

**Serve anche a disco scollegato.** Miniature, volti e vettori di ricerca restano sul Mac, quindi si continua a sfogliare e a cercare. Un
disco che manca non viene mai scambiato per foto cancellate.

**La richiesta viene capita prima di arrivare al modello.** In *pizza roma 2025*, "roma" diventa un luogo e "2025" un filtro sulla data;
solo "pizza" viene cercato per contenuto, tra le foto che passano i filtri. I risultati vanno dal tipo di corrispondenza più certo al meno
certo: categoria, luogo, testo, somiglianza visiva.

**La GPU solo quando conviene.** Su un M2 con 8 GB, CoreML porta l'analisi di un'immagine da 117 a 29 ms, ma richiede circa tre minuti di
preparazione: si usa solo oltre le 3.000 foto. Il riconoscimento dei volti passa da 55 a 9 ms a volto ed è pronto in circa un secondo,
quindi lì è la scelta di serie. I risultati sono identici.

**L'app e il suo server vivono insieme.** Il guscio tiene aperta una pipe verso il server. Se l'app si chiude o si blocca, la pipe si chiude
e il server si ferma da solo: in sottofondo non resta nulla.

**Due lingue, fino in fondo.** Non solo i pulsanti: cambiano anche le date nelle ricerche (*estate scorsa*, *last summer*), le categorie e
i nomi dei luoghi. *Roma* e *Rome* trovano le stesse foto in entrambe, e un test fallisce se a una frase manca la traduzione.

**Prima la privacy: nessuna foto esce dal tuo Mac, a meno che non la condivida tu.** Volti, testo e ricerca si elaborano in locale. A
OpenStreetMap arrivano solo i nomi delle tue città e dei paesi, i luoghi che cerchi e la zona di mappa sullo schermo; la posizione GPS di una
foto parte solo quando premi *Mostra indirizzo*. Nella guida c'è [tutto ciò che esce dal Mac, quando e verso chi](docs/GUIDA.md#cosa-esce-dal-mac).

## Provala

Serve un Mac con [Homebrew](https://brew.sh).

```bash
brew install python@3.14 exiftool ffmpeg
./avvia.command         # prepara tutto, poi apre il browser
./app/crea-app.sh       # facoltativo: crea l'app per Mac
```

Al primo avvio scarica i modelli (1,7 GB). Quando ha finito, apri **Impostazioni**, scegli la cartella con le tue foto e premi **Aggiorna la
libreria**. Per importare da un telefono via USB serve anche `brew install android-platform-tools`.

I test si lanciano con `.venv/bin/python -m unittest discover tests`.

## Licenza

[MIT](LICENSE) per il codice di questo progetto. Il logo è escluso. I modelli per i volti sono **solo per uso non commerciale** e si
scaricano a parte. Leaflet, GeoNames, OpenStreetMap e gli altri componenti sono elencati in [THIRD_PARTY.md](THIRD_PARTY.md).
