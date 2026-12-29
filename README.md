<p><img src="docs/img/banner.webp" width="100%" alt="Lollos Foto: your photos, on your drive and your Mac"></p>

<p>
  <img src="https://img.shields.io/badge/macOS-12.3%2B-4b5fe0?style=flat-square&logo=apple&logoColor=white" alt="macOS 12.3 or later">
  <img src="https://img.shields.io/badge/Python-3.14-4b5fe0?style=flat-square&logo=python&logoColor=white" alt="Python 3.14">
  <img src="https://img.shields.io/badge/frontend-vanilla%20JS-4b5fe0?style=flat-square" alt="Frontend in vanilla JavaScript">
  <img src="https://img.shields.io/badge/licence-MIT-4b5fe0?style=flat-square" alt="MIT licence">
</p>

**English** · [Italiano](README.it.md)

A photo library for macOS in the style of Google Photos, for pictures that live on an external hard drive. Search, faces, places and
text recognition all run on the Mac: no account, no upload.

I use it on my own library of about 18,000 photos and videos. The app is in English and Italian, and follows the language of the Mac.

**[What it does](#what-it-does)** · **[But why?](#but-why)** · **[How it works](#how-it-works)** · **[Design decisions](#design-decisions)** · **[Run it](#run-it)** · **[Full guide](docs/GUIDE.md)**

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/timeline-dark.webp">
  <img src="docs/img/timeline-light.webp" width="100%" alt="The timeline: photos grouped by day, with city and neighbourhood">
</picture>
</p>

## What it does

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/search-map-dark.webp">
  <img src="docs/img/search-map-light.webp" width="100%" alt="Left: a search for mountains in September 2026. Right: photos grouped on a map of Europe">
</picture>
</p>

- **Search in plain words.** Places, dates, people, objects and text in the picture, also combined: *pizza rome 2025*, *sunset by the sea*,
  *from 3 to 10 august*. It shows what it understood, so you can correct it.
- **Places.** City and neighbourhood for every photo, a map with clusters and a heatmap, and the photos taken nearby.

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/video-info-dark.webp">
  <img src="docs/img/video-info-light.webp" width="100%" alt="Left: a video playing. Right: a photo with its information panel">
</picture>
</p>

- **One viewer for everything.** Photos, RAW files, videos, Motion Photos, and panoramas you can look around in.
- **What is in a photo.** Date, place, people, categories and the text read from the image, next to the picture.
- **People.** Faces are grouped automatically. You name them, merge groups, and draw a box around anyone it missed.
- **Tidying up.** RAW and JPG shown as one item, duplicates pointed out but never deleted, about 140 automatic categories.
- **In and out.** Import from an Android phone or a folder, copying only what is missing. Share the originals as a zip with a link.

<sub>The screenshots show a demo library: the landscapes are computer-drawn, not real photos.</sub>

## But why?

The photos that tell the story of my life are on a hard drive I can carry with me. I wanted a tool just as portable: open it when I feel
like it, find the picture I have in mind, put things in order, close it.

There are good tools for this, from self-hosted servers like [Immich](https://immich.app) to photo managers for the Mac. But a server is
made to stay on, with its storage always attached. And I never found the rest in one place: a search that takes place, date and subject in
one sentence, imports from my phone with every copy verified, and a library that is still useful when the drive is in a drawer.

My memories fit in a pocket. The tool to find them should too, so I built my own.

## How it works

<p>
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/schema-dark.svg">
  <img src="docs/img/schema-light.svg" width="100%" alt="Diagram: photos go from the phone or SD card to the external drive; the Mac reads them, analyses dates, places, faces, text and content, and keeps a local cache that Lollos Foto uses. Originals and videos are opened from the drive when it is connected">
</picture>
</p>

- **Backend:** Python, FastAPI and SQLite, with full-text search for the text found in photos. It answers only to `127.0.0.1`.
- **Models:** SigLIP2 for search, SCRFD and ArcFace for faces, all through ONNX Runtime; Apple's Vision framework for text.
- **Frontend:** plain JavaScript modules, no framework and no build step. The panorama viewer is written directly in WebGL.
- **App:** a small Objective-C shell around WebKit that starts and stops the server.

## Design decisions

**The originals are never touched.** The app only reads them: albums, names and hidden photos live in its own database. The one thing it
writes to the drive is new files during an import. Each one goes through a staging folder and enters the library only if its size and
MD5 match the source; for a phone, the phone itself computes the checksum.

**It is still useful with the drive unplugged.** Thumbnails, faces and search vectors stay on the Mac, so browsing and searching keep
working. A missing drive is never mistaken for deleted photos.

**A query is understood before it reaches the model.** In *pizza rome 2025*, "rome" becomes a place and "2025" a date filter; only "pizza"
is searched by content, among the photos that pass the filters. Results go from the most certain kind of match to the least: category,
place, text, visual similarity.

**The GPU only when it pays off.** On an M2 with 8 GB, CoreML takes image analysis from 117 to 29 ms per photo, but needs about three
minutes to prepare, so it is used only above 3,000 photos. Face recognition goes from 55 to 9 ms per face and is ready in about a second,
so there it is the default. The results are identical.

**The app and its server share one life.** The shell keeps a pipe open to the server. If the app quits or crashes, the pipe closes and the
server stops by itself, so nothing is left running in the background.

**Two languages, all the way down.** Not only the buttons: dates in a search (*last summer*, *estate scorsa*), categories and place names
change too. Searching for *Rome* or *Roma* finds the same photos in both, and a test fails if a sentence is missing its translation.

**Privacy first: no photo ever leaves your Mac, unless you share it.** Faces, text and search are all worked out locally. OpenStreetMap only
gets the names of your cities and countries, the places you look up and the area of the map on screen; the GPS position of a photo is sent
only when you press *Show address*. The guide lists [everything that leaves the Mac, when and to whom](docs/GUIDE.md#what-leaves-the-mac).

## Run it

You need a Mac with [Homebrew](https://brew.sh).

```bash
brew install python@3.14 exiftool ffmpeg
./avvia.command         # sets everything up, then opens the browser
./app/crea-app.sh       # optional: builds the Mac app
```

The first run downloads the models (1.7 GB). When it has finished, open **Settings**, choose the folder with your photos and press
**Update the library**. Importing from a phone over USB also needs `brew install android-platform-tools`.

The code comments are in Italian. The tests run with `.venv/bin/python -m unittest discover tests`.

## Licence

[MIT](LICENSE) for the code of this project. The logo is not included. The face models are for **non-commercial use only**, and are
downloaded separately. Leaflet, GeoNames, OpenStreetMap and the other components are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
