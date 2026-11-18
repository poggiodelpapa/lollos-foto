"""Tetti di spazio per le cache sul Mac: oltre il limite si tolgono i file usati meno di recente.

Due cache, 2 GB ciascuna:
- anteprime: le immagini grandi del visualizzatore e i video estratti dalle Motion Photo (restano tra
  una sessione e l'altra);
- video: le copie dei video adattate per il browser (si svuotano comunque alla chiusura dell'app).
Miniature, volti, modelli e database non hanno tetto: servono sempre e si rigenerano solo rianalizzando.

"Usato di recente" è la data di modifica del file, aggiornata a ogni uso con touch(): l'ultimo accesso
del file system su macOS non è affidabile per questo. Un file tolto si ricrea da solo quando serve.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Callable, Iterable

from . import config

GB = 1024 ** 3


class DiskCache:
    def __init__(self, name: str, max_bytes: int, files: Callable[[], Iterable[Path]]) -> None:
        self.name = name
        self.max_bytes = max_bytes
        self._files = files
        self._total: int | None = None   # calcolato al primo uso, poi tenuto aggiornato
        self._lock = threading.Lock()

    @staticmethod
    def touch(path: Path) -> None:
        """Segna il file come appena usato."""
        try:
            os.utime(path)
        except OSError:
            pass

    def _scan(self) -> list[tuple[float, int, Path]]:
        found = []
        for f in self._files():
            try:
                st = f.stat()
            except OSError:
                continue
            found.append((st.st_mtime, st.st_size, f))
        return found

    def added(self, path: Path) -> None:
        """Un file nuovo è entrato nella cache: se si supera il tetto, faccio spazio."""
        try:
            size = path.stat().st_size
        except OSError:
            return
        with self._lock:
            if self._total is None:
                self._total = sum(s for _, s, _ in self._scan())
            else:
                self._total += size
            if self._total > self.max_bytes:
                self._trim(keep=path)

    def _trim(self, keep: Path) -> None:
        # scendo al 90% del tetto, così non si ripulisce a ogni file nuovo
        target = int(self.max_bytes * 0.9)
        files = sorted(self._scan())
        total = sum(s for _, s, _ in files)
        for _, size, f in files:
            if total <= target:
                break
            if f == keep:
                continue
            try:
                f.unlink()
                total -= size
            except OSError:
                pass
        self._total = total

    def reset(self) -> None:
        """Dopo uno svuotamento fatto da fuori (es. "Svuota le anteprime grandi")."""
        with self._lock:
            self._total = None

    def size(self) -> int:
        return sum(s for _, s, _ in self._scan())


def _preview_files() -> Iterable[Path]:
    yield from config.PREVIEW_DIR.glob("*/*.jpg")
    for f in config.MOTION_DIR.glob("*/*.mp4"):
        if not f.name.endswith((".play.mp4", ".tmp.mp4")):
            yield f


def _video_files() -> Iterable[Path]:
    for f in config.VIDEO_DIR.glob("*.mp4"):
        if not f.name.endswith(".tmp.mp4"):
            yield f
    yield from config.MOTION_DIR.glob("*/*.play.mp4")


previews = DiskCache("anteprime", 2 * GB, _preview_files)
videos = DiskCache("video", 2 * GB, _video_files)
