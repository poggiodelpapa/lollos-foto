"""Percorsi e configurazione.

Gli originali restano sull'hard disk (library_root) e non vengono mai modificati.
Database, miniature e modelli vivono sul Mac in DATA_DIR (la cartella "cache" del progetto), così
l'app è veloce, resta tutta in una cartella e la libreria è sfogliabile (solo miniature) anche con il
disco scollegato.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

# Certificati per le connessioni sicure: una variabile SSL_CERT_FILE/SSL_CERT_DIR vuota o che punta a un file
# sparito (per esempio dopo aver tolto un vecchio Python) fa fallire ogni scaricamento. In quel caso la ignoro
# e resto sui certificati del Python in uso.
for _var in ("SSL_CERT_FILE", "SSL_CERT_DIR"):
    if _var in os.environ and not os.path.exists(os.environ[_var] or "/nonexistent"):
        del os.environ[_var]

APP_NAME = "Lollos Foto"
PROJECT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = PROJECT_DIR / "web"
DATA_DIR = Path(os.environ.get("LOLLOS_DATA") or PROJECT_DIR / "cache")

# Le versioni precedenti tenevano i dati in ~/Library/Application Support/LollosFoto: se sono ancora
# lì e la cartella del progetto non ne ha, li sposto (stesso disco: è solo un cambio di nome, immediato).
_OLD_DATA_DIR = Path.home() / "Library/Application Support/LollosFoto"
if "LOLLOS_DATA" not in os.environ and _OLD_DATA_DIR.is_dir() and not DATA_DIR.exists():
    shutil.move(str(_OLD_DATA_DIR), str(DATA_DIR))
DB_PATH = DATA_DIR / "lollos.db"
THUMB_DIR = DATA_DIR / "thumbs"
PREVIEW_DIR = DATA_DIR / "previews"
MOTION_DIR = DATA_DIR / "motion"
FACE_DIR = DATA_DIR / "faces"
MODEL_DIR = DATA_DIR / "models"
GEO_DIR = DATA_DIR / "geo"
TMP_DIR = DATA_DIR / "tmp"
CONFIG_PATH = DATA_DIR / "config.json"

IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif", "tif", "tiff", "bmp", "heic", "heif"}
RAW_EXT = {"orf", "dng", "cr2", "cr3", "nef", "arw", "rw2", "raf", "pef", "srw"}
VIDEO_EXT = {"mp4", "mov", "m4v", "avi", "mkv", "3gp", "mts", "webm"}
MEDIA_EXT = IMAGE_EXT | RAW_EXT | VIDEO_EXT

# L'app non modifica né cancella mai file esistenti nella libreria. L'unica scrittura
# possibile è l'import, lanciato a mano dall'interfaccia: aggiunge file nuovi passando
# da questa cartella di appoggio (ignorata dalla scansione).
IMPORT_TMP_DIRNAME = ".import-lollos"

DEFAULTS = {
    "library_root": "/Volumes/Foto",   # si cambia da Impostazioni
    "language": "auto",       # auto (la lingua del Mac), it, en
    "port": 8377,
    "face_min_score": 0.65,
    "face_min_size": 0.035,   # lato minimo del volto, in frazione del lato lungo della foto
    "face_similarity": 0.52,  # soglia coseno per considerare due volti la stessa persona
    "face_min_cluster": 4,
    "exclude_dirs": [],       # cartelle (relative alla libreria) da non indicizzare
    "timeline_exclude": [],   # cartelle indicizzate ma fuori dalla home: si vedono da Cartelle
    "maps_online": True,      # chiede i nomi di luogo sconosciuti a un servizio di mappe (solo il testo cercato)
}


VIDEO_DIR = DATA_DIR / "video"   # copie dei video adattate per il browser


def clear_session_cache() -> int:
    """Svuota la cache "di sessione" sul Mac: video adattati per il browser, conversioni e file temporanei.

    Si chiama alla chiusura dell'app (e, per sicurezza, all'avvio): con un uso mensile non ha senso
    tenerli occupando GB. Non tocca miniature, anteprime, volti né, ovviamente, l'hard disk.
    """
    freed = 0
    targets = list(VIDEO_DIR.glob("*.mp4")) if VIDEO_DIR.exists() else []
    if MOTION_DIR.exists():
        targets += list(MOTION_DIR.rglob("*.play.mp4"))
    if TMP_DIR.exists():
        targets += [f for f in TMP_DIR.iterdir() if f.is_file()]
    for f in targets:
        try:
            freed += f.stat().st_size
            f.unlink()
        except OSError:
            pass
    return freed


def ensure_dirs() -> None:
    for d in (DATA_DIR, THUMB_DIR, PREVIEW_DIR, MOTION_DIR, FACE_DIR, MODEL_DIR, GEO_DIR, TMP_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_PATH.read_text()))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg: dict) -> None:
    ensure_dirs()
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False))
    tmp.replace(CONFIG_PATH)


def library_root() -> Path:
    return Path(load()["library_root"])


def excluded_dirs() -> list[str]:
    return [d.strip().strip("/") for d in load().get("exclude_dirs", []) if d and d.strip().strip("/")]


def is_excluded(folder: str, excluded: list[str] | None = None) -> bool:
    """True se la cartella (relativa) è una di quelle escluse o ci sta dentro."""
    f = folder.lower()
    for e in (excluded if excluded is not None else excluded_dirs()):
        e = e.lower()
        if f == e or f.startswith(e + "/"):
            return True
    return False


def library_online() -> bool:
    root = library_root()
    try:
        return root.is_dir() and any(True for _ in os.scandir(root))
    except OSError:
        return False


def tool(name: str) -> str | None:
    """Trova un eseguibile esterno anche quando l'app parte da Finder (PATH ridotto)."""
    found = shutil.which(name)
    if found:
        return found
    for d in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        p = Path(d) / name
        if p.exists():
            return str(p)
    return None


def shard(base: Path, asset_id: int, ext: str) -> Path:
    return base / f"{asset_id % 256:02x}" / f"{asset_id}.{ext}"
