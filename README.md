<h1 align="center">
  <img src="docs/img/banner.webp" width="100%" alt="Lollos Foto: tutte le tue foto, sul tuo disco e sul tuo Mac">
</h1>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-12.3%2B-4b5fe0?style=flat-square&logo=apple&logoColor=white" alt="macOS 12.3 o successivo">
  <img src="https://img.shields.io/badge/Python-3.14-4b5fe0?style=flat-square&logo=python&logoColor=white" alt="Python 3.14">
  <img src="https://img.shields.io/badge/interfaccia-JavaScript%20puro-4b5fe0?style=flat-square" alt="Interfaccia in JavaScript puro">
  <img src="https://img.shields.io/badge/originali-sola%20lettura-1f9d55?style=flat-square" alt="Originali in sola lettura">
</p>

<p align="center">
  Libreria fotografica in stile Google Photos per le foto sull'hard disk esterno.<br>
  Ricerca, volti, luoghi e testo vengono analizzati sul Mac: nessun account, nessun upload.
</p>

<p align="center">
  <a href="#avvio"><b>Avvio</b></a> &nbsp;·&nbsp;
  <a href="#cosa-sa-fare"><b>Cosa sa fare</b></a> &nbsp;·&nbsp;
  <a href="#come-funziona"><b>Come funziona</b></a> &nbsp;·&nbsp;
  <a href="docs/GUIDA.md"><b>Guida completa</b></a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/timeline-scuro.webp">
  <img src="docs/img/timeline-chiaro.webp" width="100%" alt="La timeline: foto divise per giorno, con città e quartiere">
</picture>

## Cosa sa fare

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/GUIDA.md#ricerca"><img src="docs/img/ricerca.webp" alt="Ricerca di «montagne settembre 2026»"></a>
      <h3>Capisce quello che cerchi</h3>
      Luoghi, date, persone, oggetti e scritte, anche insieme: «pizza roma 2025», «tramonto al mare», «ferragosto 2022».<br>
      <a href="docs/GUIDA.md#ricerca">Come cercare →</a>
    </td>
    <td width="50%" valign="top">
      <a href="docs/GUIDA.md#luoghi-e-mappa"><img src="docs/img/mappa.webp" alt="Mappa dell'Europa con le foto raggruppate"></a>
      <h3>Sa dove eri</h3>
      Città e quartiere di ogni foto, mappa con segnaposto e heatmap, foto scattate lì vicino.<br>
      <a href="docs/GUIDA.md#luoghi-e-mappa">Luoghi e mappa →</a>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/GUIDA.md#visualizzatore"><img src="docs/img/video.webp" alt="Un video aperto, con i comandi di Lollos"></a>
      <h3>Apre tutto</h3>
      Foto, RAW, video, Motion Photo e panorami da esplorare, con zoom e presentazione a schermo intero.<br>
      <a href="docs/GUIDA.md#visualizzatore">Visualizzatore e tasti →</a>
    </td>
    <td width="50%" valign="top">
      <a href="docs/GUIDA.md#pannello-informazioni"><img src="docs/img/foto.webp" alt="Una foto con il pannello delle informazioni"></a>
      <h3>Racconta ogni foto</h3>
      Data, posto, persone, categorie e testo letto nell'immagine, in un pannello accanto alla foto.<br>
      <a href="docs/GUIDA.md#pannello-informazioni">Pannello informazioni →</a>
    </td>
  </tr>
</table>

| E anche | In breve |
| --- | --- |
| **[Persone](docs/GUIDA.md#persone)** | volti raggruppati da soli; dai i nomi, unisci i gruppi, aggiungi chi manca |
| **[Cose](docs/GUIDA.md#cose)** | circa 140 categorie riconosciute: selfie, gatti, treni, documenti… |
| **[Pile e duplicati](docs/GUIDA.md#pile-e-duplicati)** | RAW e JPG in un solo elemento; copie e scatti quasi uguali segnalati |
| **[Condividere](docs/GUIDA.md#condividere)** | zip degli originali e link di SwissTransfer, senza uscire dall'app |
| **[Importare](docs/GUIDA.md#importare)** | da un telefono Android o da una cartella, solo le foto che mancano |
| **[Editor](docs/GUIDA.md#editor)** | ritaglio, rotazione e colori, sempre su una copia |

<sub>Le schermate mostrano una libreria dimostrativa: i paesaggi sono disegnati al computer.</sub>

## Avvio

```bash
brew install python@3.14 exiftool ffmpeg   # una volta sola
./avvia.command                            # prepara tutto e apre il browser (Ctrl+C chiude)
./app/crea-app.sh                          # poi: crea Lollos Foto.app
```

Poi basta aprire **Lollos Foto** da Spotlight. Al primo avvio si scaricano i modelli (1,7 GB) e macOS chiede l'accesso alla
cartella Documenti e al disco esterno. [Avvio, permessi e problemi →](docs/GUIDA.md#avvio-e-chiusura)

## Come funziona

```mermaid
flowchart LR
    T["Telefono<br>o scheda SD"] -->|"import"| D[("Hard disk<br>foto e video originali")]
    D -->|"sola lettura"| A["Analisi sul Mac<br>date · luoghi · volti<br>testo · contenuto"]
    A --> C[("cache<br>database, miniature,<br>modelli")]
    C --> U["Lollos Foto<br>timeline · ricerca<br>mappa · persone"]
    D -.->|"originali e video,<br>se il disco è collegato"| U
```

- **Gli originali non si toccano.** Lollos li legge soltanto. L'unica cosa che scrive sul disco sono i file nuovi, quando importi.
- **Funziona anche senza disco.** Con le miniature sul Mac puoi sfogliare e cercare; per originali e video serve collegarlo.
- **Ad app chiusa non gira nulla.** Il server parte con l'app, risponde solo a questo Mac e si ferma con "Esci".
- **In rete va il minimo.** Riquadri della mappa, nomi di luoghi e città, download dei modelli:
  [l'elenco completo è qui](docs/GUIDA.md#cosa-esce-dal-mac).

## Guida

Tutti i dettagli sono in **[docs/GUIDA.md](docs/GUIDA.md)**:

| Usarla | Capirla | Metterci mano |
| --- | --- | --- |
| [Avvio e chiusura](docs/GUIDA.md#avvio-e-chiusura) | [Dove stanno i dati](docs/GUIDA.md#dove-stanno-i-dati) | [Requisiti](docs/GUIDA.md#requisiti) |
| [Sfogliare](docs/GUIDA.md#sfogliare) | [Aggiornare la libreria](docs/GUIDA.md#aggiornare-la-libreria) | [Modelli e prestazioni](docs/GUIDA.md#modelli-e-prestazioni) |
| [Tasti](docs/GUIDA.md#tasti) | [Cosa esce dal Mac](docs/GUIDA.md#cosa-esce-dal-mac) | [Struttura del codice](docs/GUIDA.md#struttura-del-codice) |
| [Ricerca](docs/GUIDA.md#ricerca) | [Cosa non fa](docs/GUIDA.md#cosa-non-fa-per-scelta) | [Comandi e prove](docs/GUIDA.md#comandi-e-prove) |

---

<sub>Luoghi: <a href="https://www.geonames.org">GeoNames</a> (CC BY 4.0) · Mappa: © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> ·
Il modello dei volti (buffalo_l) ha una licenza per uso non commerciale.</sub>
