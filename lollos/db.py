"""Database SQLite: schema e connessioni."""
from __future__ import annotations

import sqlite3
import threading

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS assets (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,          -- relativo a library_root, con '/'
    folder TEXT NOT NULL,
    name TEXT NOT NULL,
    ext TEXT NOT NULL,
    kind TEXT NOT NULL,                 -- image | raw | video
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    taken_at TEXT,                      -- ora locale 'YYYY-MM-DDTHH:MM:SS'
    taken_ts INTEGER,                   -- taken_at letto come UTC, per ordinare
    taken_src TEXT,                     -- exif | name | folder | mtime
    width INTEGER, height INTEGER,      -- già orientati
    duration REAL,
    lat REAL, lon REAL, alt REAL,
    city TEXT, admin TEXT, country TEXT, cc TEXT,
    make TEXT, model TEXT, lens TEXT,
    iso INTEGER, fnumber REAL, exposure REAL, focal REAL,
    subtype TEXT,                       -- pano | pano360 | portrait | night | motion | screenshot | ...
    is_motion INTEGER NOT NULL DEFAULT 0,
    hash TEXT,
    stack_key TEXT,
    stack_primary INTEGER NOT NULL DEFAULT 1,
    stack_count INTEGER NOT NULL DEFAULT 1,
    favorite INTEGER NOT NULL DEFAULT 0,
    hidden INTEGER NOT NULL DEFAULT 0,  -- nascosta dalla libreria (il file resta dov'è)
    missing INTEGER NOT NULL DEFAULT 0,
    meta_done INTEGER NOT NULL DEFAULT 0,
    geo_done INTEGER NOT NULL DEFAULT 0,
    thumb_done INTEGER NOT NULL DEFAULT 0,   -- 1 ok, -1 errore
    clip_done INTEGER NOT NULL DEFAULT 0,    -- 1 ok, 2 saltato, -1 errore
    faces_done INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    added_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS assets_taken ON assets(taken_ts);
CREATE INDEX IF NOT EXISTS assets_name ON assets(name, size);
CREATE INDEX IF NOT EXISTS assets_stack ON assets(stack_key);
CREATE INDEX IF NOT EXISTS assets_hash ON assets(hash);

CREATE TABLE IF NOT EXISTS embeddings (
    asset_id INTEGER PRIMARY KEY REFERENCES assets(id) ON DELETE CASCADE,
    vec BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS people (
    id INTEGER PRIMARY KEY,
    name TEXT,
    cover_face_id INTEGER,
    hidden INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS faces (
    id INTEGER PRIMARY KEY,
    asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    x1 REAL, y1 REAL, x2 REAL, y2 REAL,  -- normalizzati 0..1
    score REAL,
    vec BLOB NOT NULL,
    person_id INTEGER REFERENCES people(id) ON DELETE SET NULL,
    locked INTEGER NOT NULL DEFAULT 0    -- 1: assegnazione decisa a mano, non toccare
);
CREATE INDEX IF NOT EXISTS faces_asset ON faces(asset_id);
CREATE INDEX IF NOT EXISTS faces_person ON faces(person_id);

CREATE TABLE IF NOT EXISTS albums (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS album_assets (
    album_id INTEGER NOT NULL REFERENCES albums(id) ON DELETE CASCADE,
    asset_id INTEGER NOT NULL REFERENCES assets(id) ON DELETE CASCADE,
    added_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (album_id, asset_id)
);

CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT);
"""

_local = threading.local()


def connect() -> sqlite3.Connection:
    """Una connessione per thread."""
    con = getattr(_local, "con", None)
    if con is None:
        config.ensure_dirs()
        con = sqlite3.connect(config.DB_PATH, timeout=60, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=60000")
        _local.con = con
    return con


def init() -> None:
    con = connect()
    con.executescript(SCHEMA)
    cols = {r["name"] for r in con.execute("PRAGMA table_info(assets)")}
    if "ocr_done" not in cols:  # 1 letto, -1 errore
        con.execute("ALTER TABLE assets ADD COLUMN ocr_done INTEGER NOT NULL DEFAULT 0")
    fcols = {r["name"] for r in con.execute("PRAGMA table_info(faces)")}
    if "ignored" not in fcols:  # 1 = tolto a mano dalla foto (stampa su una maglietta, statua, sconosciuto)
        con.execute("ALTER TABLE faces ADD COLUMN ignored INTEGER NOT NULL DEFAULT 0")
    pcols = {r["name"] for r in con.execute("PRAGMA table_info(people)")}
    if "cover_manual" not in pcols:  # 1 = copertina scelta a mano
        con.execute("ALTER TABLE people ADD COLUMN cover_manual INTEGER NOT NULL DEFAULT 0")
    if "district" not in cols:  # quartiere / zona dentro la città (es. Roma -> Trieste)
        con.execute("ALTER TABLE assets ADD COLUMN district TEXT")
    _fix_face_boxes(con)
    con.commit()


def _fix_face_boxes(con: sqlite3.Connection) -> None:
    """Le versioni precedenti salvavano alcune coordinate dei volti come byte (float32 di numpy): le converto."""
    import struct
    rows = con.execute("SELECT id, x1, y1, x2, y2, score FROM faces WHERE typeof(x1)='blob' OR typeof(y1)='blob'"
                       " OR typeof(x2)='blob' OR typeof(y2)='blob' OR typeof(score)='blob'").fetchall()
    for r in rows:
        vals = [struct.unpack("<f", v)[0] if isinstance(v, bytes) else v for v in (r["x1"], r["y1"], r["x2"], r["y2"], r["score"])]
        con.execute("UPDATE faces SET x1=?, y1=?, x2=?, y2=?, score=? WHERE id=?", (*vals, r["id"]))


def backup_if_due(keep: int = 2, min_hours: float = 1) -> str | None:
    """Copia di sicurezza del database (sul Mac, in DATA_DIR/backups).

    Solo quando serve: se dall'ultima copia il database è cambiato (nomi, album, preferiti,
    nuove foto). Non c'è nulla di pianificato: succede mentre l'app è aperta. Tiene le ultime `keep`.
    """
    import time
    folder = config.DATA_DIR / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(folder.glob("lollos-*.db"))
    if existing:
        last = existing[-1].stat().st_mtime
        wal = config.DB_PATH.with_name(config.DB_PATH.name + "-wal")
        changed = max(p.stat().st_mtime for p in (config.DB_PATH, wal) if p.exists())
        if changed <= last or time.time() - last < min_hours * 3600:
            return None
    dest = folder / f"lollos-{time.strftime('%Y%m%d-%H%M')}.db"
    tmp = dest.with_suffix(".tmp")
    src = sqlite3.connect(config.DB_PATH, timeout=60)
    out = sqlite3.connect(tmp)
    try:
        src.backup(out)
    finally:
        out.close()
        src.close()
    tmp.replace(dest)
    for old in sorted(folder.glob("lollos-*.db"))[:-keep]:
        old.unlink(missing_ok=True)
    return str(dest)


def kv_get(key: str, default: str | None = None) -> str | None:
    row = connect().execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def kv_set(key: str, value: str) -> None:
    con = connect()
    con.execute("INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
    con.commit()


# Condizione comune: ciò che compare in libreria (non nascosto, non sparito dal disco).
VISIBLE = "hidden=0 AND missing=0"
