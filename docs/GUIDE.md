# Lollos Foto guide

Everything about how to use it and how it works. For a quick overview there is the [README](../README.md).

[Versione italiana](GUIDA.md)

## Contents

**Using it**

- [Starting and quitting](#starting-and-quitting): [the app](#the-app) · [in the browser](#in-the-browser) · [macOS permissions](#macos-permissions) · [rebuilding the app](#rebuilding-the-app) · [language](#language)
- [Browsing](#browsing): [timeline and grid](#timeline-and-grid) · [photo dates](#photo-dates) · [stacks and duplicates](#stacks-and-duplicates)
- [Viewer](#viewer): [keys](#keys) · [information panel](#information-panel) · [video](#video) · [Motion Photos](#motion-photos) · [panoramas](#panoramas) · [editor](#editor)
- [Search](#search): [dates](#dates-in-a-search) · [places](#places-in-a-search) · [text in photos](#text-in-photos) · [things](#things)
- [People](#people): [adding someone who is missing](#adding-someone-who-is-missing)
- [Places and map](#places-and-map): [neighbourhoods](#neighbourhoods) · [map](#map) · [address of a photo](#address-of-a-photo)
- [Sharing](#sharing)
- [Importing](#importing)

**Understanding it**

- [Where the data is](#where-the-data-is): [drive not connected](#drive-not-connected) · [deleted or moved files](#deleted-or-moved-files) · [space on the Mac](#space-on-the-mac) · [backup](#backup)
- [Updating the library](#updating-the-library): [folders left out](#folders-left-out)
- [What leaves the Mac](#what-leaves-the-mac)
- [What it does not do (on purpose)](#what-it-does-not-do-on-purpose)

**Working on it**

- [Requirements](#requirements)
- [Models and performance](#models-and-performance)
- [Code structure](#code-structure)
- [Commands and tests](#commands-and-tests)

---

## Starting and quitting

### The app

Open **Lollos Foto** from the launcher or Spotlight (it is in Applications): the server starts and the app opens in its own window, without
a browser.

- Closing the window does not quit the app: it stays in the Dock and a click opens it again.
- "Quit" (`⌘Q`) stops everything. If photos are being analysed or imported, it asks first.
- Links to other sites open in the browser, saved files go to Downloads. "Open in Browser" is in the View menu.
- When the app is closed nothing runs: no background services.

The window uses WebKit, the web engine of macOS: Firefox on the Mac cannot create standalone apps. If the server is already running from
`avvia.command`, the app uses that one and leaves it running when it quits.

### In the browser

Double-click `avvia.command`: the server runs in the Terminal and the interface opens in the browser, at <http://127.0.0.1:8377>. Quit with
`Ctrl+C`.

### macOS permissions

The first time, macOS may ask for access to the Documents folder and to the external drive: allow it. It asks once more after every
`app/crea-app.sh`, because to macOS a rebuilt app is a new app.

### Rebuilding the app

The app is only a shell: the program stays in the project folder. If you move the folder, change the logo or edit `app/avviatore.m`, run
`./app/crea-app.sh` again. If the app does not start, the messages are in `cache/app.log`.

### Language

English or Italian: the first one in the list of languages set on the Mac, English if there is neither. You can choose it yourself in
Settings → Language. The interface, place names, categories and the words understood by the search all change. Neighbourhood names follow at the
next "Update the library", and the menus of the Mac app when you reopen it.

<sub>[↑ Contents](#contents)</sub>

## Browsing

### Timeline and grid

- **Photos**: a timeline by day, with a bar of years on the right.
- **Explore, Favourites, Albums, Folders**: plus "On this day" and photos similar to the one you have open.
- A click on the date, at the top of the viewer or in the information panel, goes to that day in the timeline.
- When you close a photo, it goes back to its thumbnail.

### Photo dates

The EXIF date is used; if it is missing, the date comes from the file name or from the `YYYY-MM` folder. The `PXL_` names of Pixel phones have
the time in UTC: it is turned into the time of the place where the photo was taken (time zone worked out offline from the coordinates, with
GeoNames data), or of the Mac if the photo has no location.

### Stacks and duplicates

RAW+JPG, original+edited and the COVER/ORIGINAL shots of Pixel phones appear as one item. In the viewer, above the photo, a selector switches
between versions with clear names: "Original", "Edited", "RAW", "Long exposure", "Without effect"; if two are the same the format is added,
for example "Edited · PNG". Zoom, Edit, Show in Finder and the information panel follow the chosen version.

The **Duplicates** page lists identical files and almost identical shots: it only points them out, it never deletes them.

<sub>[↑ Contents](#contents)</sub>

## Viewer

Full-screen photos with zoom and a strip of the nearby thumbnails. The controls fade after a moment and come back when you move the mouse.
"Show in Finder" opens the folder of the original.

### Keys

| Where | Key | What it does |
| --- | --- | --- |
| Photo | `←` `→` | previous and next photo |
| | `F` | favourite |
| | `I` | information panel |
| | `Space` | full-screen slideshow (`Esc` ends it) |
| | `P` | [panorama](#panoramas) |
| | `Esc` | closes |
| Video | `Space` | pause and resume |
| | `M` | mute |
| | `Shift+←` `Shift+→` | skip 5 seconds |
| | double click | full screen (`Esc` leaves it) |
| Grid | `/` | search |
| | `Shift+click` | select a range |
| | `⌘A` | select all |

On a touch screen: pinch and double tap to zoom, swipe sideways to change photo, drag down to go back to the list.

### Information panel

Date, file, place with a small map, people, categories and the text read in the photo (which can be copied). A click on a named face opens the
person; on "Who is this?" it asks for the name; the small x at the top right removes the face from the photo, after a confirmation.

### Video

The controls belong to Lollos and are the same in the app and in the browser (`web/js/player.js`): pause, position, volume and full screen,
above the strip of thumbnails. The volume you choose is remembered. With the drive not connected you see a frame, to look at and zoom like a
photo.

Videos with audio the browser cannot read (Olympus in PCM, some Pixel ones) are adapted on the Mac the first time you open them, without
re-encoding the picture. The copies take up at most 2 GB and are deleted when you quit the app ("Quit", `Ctrl+C` or closing the Terminal
window), and in any case the next time it starts.

### Motion Photos

"Motion" at the top plays the video embedded in the photo. A click, `Esc` or "Motion" again goes back to the photo.

### Panoramas

"Panorama" at the top opens the photo as a scene to look around in: drag or use the arrows; scroll, pinch, `+` and `-` to zoom; `Esc` goes back
to the photo. Where the photo does not reach you see its own colours, blurred (`web/js/pano.js`).

Files with GPano data (Pixel 7a) say how many degrees they cover. For the others (Pixel 9a, Redmi) the width is estimated: the short side is
taken as 59°, and if the phone was tilted straight lines may stay slightly curved.

### Editor

Crop, rotation, brightness, contrast and saturation. It saves a copy in Downloads, never over the original.

<sub>[↑ Contents](#contents)</sub>

## Search

It understands the request, combined ones too ("pizza rome 2025"), and shows at the top what it understood:

| What | Examples |
| --- | --- |
| Places, down to neighbourhoods, stations and monuments | "Tiburtina", "Navona" |
| Dates | "august 2025", "christmas", "from 3 to 10 august 2025" |
| People | the names you gave to the faces |
| Types | "videos 2026" |
| Content | "sunset by the sea" |
| Text written in the photo | "Rivoli", "Trenitalia" |

The result tabs are always in the same order, from the most certain to the least certain: category, place, written text, visual similarity.

### Dates in a search

Any form works: "27 march 2025", "march 27, 2025", "27/3/25", "2025-03-27", "march 2024", "summer 2023", "last summer", "christmas", "easter
2025", "from 3 to 10 august 2025", "august 3-10", "from march to may 2024", "the 90s", "yesterday", "last month", "last year". Without a year they
apply to every year ("27 march", "christmas").

Numeric dates put the day first, unless the region of the Mac is the United States: there "3/8" is March 8.

### Places in a search

City, region and country names work in both languages ("Rome" and "Roma"). Names the app does not know (streets, squares, stops, venues:
"Garibaldi", "via Toledo") are looked up on OpenStreetMap, free and without a key. The service receives the text you typed, with the countries
that appear in your library; matching it with the photos happens on the Mac. It can be turned off in Settings.

### Text in photos

Signs, plaques, menus, tickets and screenshots are read with the text recognition of macOS and become searchable. Photos with text are read
again in high-resolution tiles, for small print, and the place names in your library help correct the reading. If a word does not appear
exactly, the search tries words that differ by one letter.

### Things

About 140 categories recognised automatically, modelled on those of Google Photos (Selfies, Pizza, Cats, Sunsets, Trains, Documents, Notes…),
searchable by name with synonyms and plurals. The dictionary is in `lollos/vocab.py`, one line per category: you can extend it and then press
"Update the library".

<sub>[↑ Contents](#contents)</sub>

## People

Faces are grouped into people: name them, merge groups, correct a single face. On a person's page the "Faces" view shows every face cropped:
you choose the cover and remove the wrong ones. Groups made only of small or blurred faces are not created.

### Adding someone who is missing

"Add", below the faces in the information panel, adds by hand a person the recognition did not find:

1. drag a box on the photo around the person (known faces stay visible as a guide, `Esc` cancels);
2. choose the name.

If the box contains a recognisable face, it also helps to recognise that person in other photos; if not (from behind, covered) it applies to
this photo only. Faces added by hand stay when the photo is analysed again, without duplicates.

<sub>[↑ Contents](#contents)</sub>

## Places and map

Cities and countries are worked out offline from the GPS data of the photos.

### Neighbourhoods

Every photo has a city and a neighbourhood ("Rome – Rione Trastevere", "Rome – Rione Monti"). The boundaries are downloaded once from
OpenStreetMap, sending only the names of the city and country; photos are assigned to them on the Mac. Where OpenStreetMap has no boundaries,
the nearest GeoNames neighbourhood is used.

### Map

Markers or heatmap. A click on a group zooms the map in until the photos separate; if they are in the same spot it lists them in the side panel.
A click on a photo, or on the small map in the information panel, selects it and highlights it on the map, with a card that shows it together
with the photos taken nearby.

At the last zoom level the map enlarges the tiles of level 18: OpenStreetMap draws those of level 19 only on request, and they often arrive
late. A tile that does not arrive is requested again automatically, and meanwhile the one from the previous level stays in place.

### Address of a photo

"Show address", in the information panel, asks OpenStreetMap for the name of the place and its address ("Museo Egizio, Turin — Via Accademia
delle Scienze 6, 10123 Turin"). It sends the coordinates of that photo, and only when you press the button. The result is saved.

<sub>[↑ Contents](#contents)</sub>

## Sharing

1. **Select** the photos. "Select all" at the top or `⌘A` takes the whole search, person or album you are looking at.
2. Press **Share** in the selection bar, then **Create and send**. The originals are copied as they are, with the date and location of each shot,
   into a zip in the Downloads folder. If you stop, the unfinished zip is removed.
3. The **Send with SwissTransfer** window opens with the zip already added. It is sent only when you press the transfer button of the site.
4. As soon as the page shows the link, the window closes and Lollos shows it with a **Copy** button. From there "Move the zip to the Trash" removes
   the zip from Downloads: it is already on SwissTransfer, and it can be recovered from the Trash.

The links stay in Settings → Shared links with their expiry date; expired ones are under "Show expired". Above 50 GB, the SwissTransfer limit per
transfer, Lollos warns you first and only creates the zip.

The window is the real SwissTransfer site, with its own look. Bot checks, the code sent by email and the terms of use are those of the site: the
terms have to be accepted the first time, then they are remembered on the Mac (`cache/swisstransfer`). An
[automatic check](#commands-and-tests) tells you whether the window still works with the site.

If you like, you can add your own styling, as with a browser extension: the files `theme.css` and `theme.js` in `cache/swiss`, if they exist, are
loaded on top of the page.

<sub>[↑ Contents](#contents)</sub>

## Importing

The **Import** page. Two ways:

1. **Android phone over USB** (adb): turn on USB debugging on the phone once, connect it, allow access. The app lists the photos, compares them
   with the library and shows a plan month by month.
2. **From a folder**: SD card, a folder copied with OpenMTP, an unpacked archive.

The rules:

- it copies only what is missing, into `YYYY/YYYY-MM/` folders;
- it never overwrites: if a name is already used by a different file, it saves as `name (2).jpg`;
- it deletes nothing from the phone;
- every file goes through a staging folder (`.import-lollos`) and enters the library only if its size and MD5 checksum match the original (computed
  by the phone itself). Otherwise it tries once more, then the file is left out and reported.

<sub>[↑ Contents](#contents)</sub>

---

## Where the data is

| What | Where |
| --- | --- |
| Original photos and videos | on the drive, in the folder chosen in Settings |
| Database, thumbnails, faces, models | on the Mac, in the `cache` folder of the project (not in git) |

**The originals are only read.** The app never changes, moves or deletes the files in the library. "Hide" and albums act only on the database.

### Drive not connected

The library can still be browsed and searched through the thumbnails. Opening the originals, playing videos and indexing need the drive.

### Deleted or moved files

If you delete or move them in the Finder, with the drive connected the app notices by itself (when it opens, and when you open that photo) and
removes them from the library. A disconnected drive does not count as a deletion: in that case the photos stay, with the preview saved on the
Mac.

### Space on the Mac

| What | Limit |
| --- | --- |
| Large previews of the viewer and Motion Photo videos | 2 GB |
| Videos adapted for the browser | 2 GB, emptied when you quit |
| Thumbnails, faces, models | none |

Above the limit, the files opened least recently are removed; they are created again when needed.

### Backup

The last 2 copies of the database are in `cache/backups`. They are made only when you open the app and something has changed.

<sub>[↑ Contents](#contents)</sub>

## Updating the library

"Update the library" (bottom left or in Settings) looks for new files and analyses them. It can be resumed: if you stop it, it continues from
where it was. A damaged file does not block it: exiftool, ffmpeg and sips have a time limit, and a file that does not respond is skipped (its
date comes from the name or the folder).

### Folders left out

- **Excluded** (Settings → Folders excluded from indexing): they are not indexed.
- **Out of the timeline** (Settings → Folders kept out of the timeline): indexed, and visible from Folders and search, but not in the Photos
  timeline.

<sub>[↑ Contents](#contents)</sub>

## What leaves the Mac

Your photos never do, except the ones you decide to [share](#sharing). The rest is this:

| When | To whom | What is sent |
| --- | --- | --- |
| First start | Hugging Face, GeoNames | nothing of yours: it downloads the models and place data |
| Updating the library | GeoNames, OpenStreetMap | which countries and cities appear in your photos |
| Looking at the map, or at the small map of a photo | OpenStreetMap | the area shown |
| Searching for a place the app does not know | OpenStreetMap | the text you typed and the countries in your library |
| Pressing "Show address" | OpenStreetMap | the coordinates of that photo |
| Sharing | SwissTransfer | the zip you created |

Looking up unknown places and "Show address" are turned off together in Settings.

<sub>[↑ Contents](#contents)</sub>

## What it does not do (on purpose)

- It does not delete or rename files: use the Finder for that.
- It does not cast to a TV: the server answers only to this Mac (`127.0.0.1`), not to the home network.

<sub>[↑ Contents](#contents)</sub>

---

## Requirements

- macOS with Python 3.14 from Homebrew. The Python libraries, including `pywebview` for the SwissTransfer window, are in `requirements.txt`:
  `avvia.command` installs them.
- `exiftool` and `ffmpeg`: `brew install exiftool ffmpeg`
- `adb`, only for importing over USB: `brew install android-platform-tools`

The models (1.7 GB) are downloaded automatically the first time and checked (published size and sha256): an interrupted or damaged download is
thrown away and tried again at the next start.

<sub>[↑ Contents](#contents)</sub>

## Models and performance

| What for | Model |
| --- | --- |
| Search by content and categories | SigLIP2 ViT-B/16 multilingual, the one Immich suggests for languages other than English |
| Faces | SCRFD + ArcFace (buffalo_l, licensed for non-commercial use) |
| Text in photos | the text recognition of macOS (Vision) |

They all run locally. Faces use CoreML (the GPU and Neural Engine of the Mac: 2-6 times faster on an M2, identical results). The search model
switches to CoreML only above 3,000 photos to analyse, because preparing it takes about 3 minutes (measurements in `lollos/ml.py`). If CoreML is
not available, the CPU is used.

In `lollos/ml.py` the `CLIP_MODEL` line chooses the search model. The large version (ViT-L/16, 3.6 GB) is a little more accurate, but on a Mac
with 8 GB it takes hours to analyse the library again and 2.3 GB of memory for every search.

Place data: GeoNames (CC BY 4.0). Map: © OpenStreetMap. The licences are in [THIRD_PARTY.md](../THIRD_PARTY.md).

<sub>[↑ Contents](#contents)</sub>

## Code structure

| Folder | What it contains |
| --- | --- |
| `lollos/` | Python backend (FastAPI + SQLite) |
| `app/` | the window of Lollos Foto.app (Objective-C, WebKit) and the script that builds it |
| `web/` | interface in plain JavaScript, no build step: core, grid, viewer, player, pano, editor, views, app, i18n |
| `tests/` | tests for dates, categories and translations |
| `docs/` | the guides and the images of the READMEs |

Inside `lollos/`:

| File | What it does |
| --- | --- |
| `server.py` | API and web server |
| `scanner.py` | scanning, EXIF, dates, stacks |
| `jobs.py` | indexing in the background |
| `media.py` | thumbnails, previews, RAW, video |
| `cache.py` | space limits for previews and videos |
| `ml.py` | ONNX models: search and faces |
| `people.py` | grouping faces |
| `ocr.py` | text written in photos (Vision) |
| `query.py` | understands the search |
| `dates.py` | dates written in the search, in both languages |
| `search.py` | in-memory index of the vectors |
| `vocab.py`, `tags.py` | dictionary of categories, and assigning them to photos |
| `geo.py` | from coordinates to city, offline |
| `gazetteer.py` | points of interest near the photos |
| `maps.py`, `districts.py` | places and neighbourhood boundaries from OpenStreetMap |
| `importer.py` | importing from a phone or folder |
| `share.py` | zips to share, saved links |
| `swisswin.py`, `swiss/` | SwissTransfer window (pywebview), with the script that reads the link and the page used by the check |
| `swissprova.py` | automatic check of that window |
| `i18n.py`, `en.py` | language of the app, and the server texts in English |

The texts in the code are in Italian; the English ones are in `lollos/en.py` (server) and `web/js/en.js` (interface). Code comments are in
Italian.

The logo is `web/img/logo.png`, the same as the app's; the small sizes `logo-32/64/180/256/512.png` are made from it.

<sub>[↑ Contents](#contents)</sub>

## Commands and tests

Index without opening the interface:

```bash
.venv/bin/python -m lollos index
```

Run the tests (dates in both languages, categories, no text without a translation):

```bash
.venv/bin/python -m unittest discover tests
```

Check that the SwissTransfer window still works (about 10 seconds, sends nothing; its messages are in Italian):

```bash
.venv/bin/python -m lollos.swisswin --prova
```

It opens the site, checks the form, adds a test zip, then tries to read the link on the reconstruction of the final page in
`lollos/swiss/prove/`. With `--immagini <folder>` it saves an image for each step.

<sub>[↑ Contents](#contents)</sub>
