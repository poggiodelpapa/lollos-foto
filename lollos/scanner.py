"""Scansione della libreria (sola lettura): elenco file, metadati EXIF, date, pile."""
from __future__ import annotations

import json
import os
import re
import select
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import config, db, i18n

Progress = Callable[[int, int, str], None]


# --------------------------------------------------------------------------- exiftool

class ExifTool:
    """Un solo processo exiftool tenuto aperto (-stay_open): molto più veloce di uno per file.

    Ogni richiesta ha un tempo massimo. Se exiftool si blocca o si chiude (un file corrotto può farlo),
    il processo viene riavviato e il gruppo riletto un file alla volta: il file che dà problemi resta
    senza metadati (la data arriva dal nome o dalla cartella) e gli altri si leggono normalmente.
    """

    TAGS = [
        "-DateTimeOriginal", "-CreateDate", "-OffsetTimeOriginal", "-GPSLatitude", "-GPSLongitude",
        "-GPSAltitude", "-Make", "-Model", "-LensModel", "-ISO", "-FNumber", "-ExposureTime",
        "-FocalLength", "-ImageWidth", "-ImageHeight", "-Orientation", "-Rotation", "-Duration",
        "-MotionPhoto", "-MicroVideo", "-ProjectionType", "-UsePanoramaViewer",
    ]
    TIMEOUT_BASE = 30.0      # secondi per richiesta, più…
    TIMEOUT_PER_FILE = 1.5   # …questi per ogni file (un hard disk che si risveglia ci mette qualche secondo)
    _READY = b"{ready}\n"

    def __init__(self) -> None:
        self.exe = config.tool("exiftool")
        if not self.exe:
            raise RuntimeError(i18n.t("exiftool non trovato (installalo con: brew install exiftool)"))
        self.skipped: list[str] = []   # file saltati perché exiftool si bloccava
        self._start()

    def _start(self) -> None:
        self.p = subprocess.Popen(
            [self.exe, "-stay_open", "True", "-@", "-"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        )

    def _restart(self) -> None:
        self.p.kill()
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        self._start()

    def _run(self, args: list[str], timeout: float) -> bytes:
        """Manda una richiesta e legge la risposta fino a {ready}. TimeoutError se non arriva in tempo."""
        assert self.p.stdin and self.p.stdout
        try:
            self.p.stdin.write(("\n".join(args) + "\n-execute\n").encode("utf-8"))
            self.p.stdin.flush()
        except OSError as e:
            raise RuntimeError(i18n.t("exiftool si è chiuso inaspettatamente")) from e
        fd = self.p.stdout.fileno()
        deadline = time.monotonic() + timeout
        out = bytearray()
        while not (out.endswith(self._READY) and (len(out) == len(self._READY) or out[-len(self._READY) - 1] == 10)):
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([fd], [], [], left)[0]:
                raise TimeoutError
            chunk = os.read(fd, 1 << 16)
            if not chunk:
                raise RuntimeError(i18n.t("exiftool si è chiuso inaspettatamente"))
            out += chunk
        return bytes(out[:-len(self._READY)])

    def metadata(self, paths: Iterable[Path]) -> dict[str, dict]:
        """Metadati per un gruppo di file. Chiave: percorso assoluto."""
        paths = [str(p) for p in paths]
        if not paths:
            return {}
        args = ["-json", "-n", "-fast2", "-charset", "filename=utf8",
                "-api", "QuickTimeUTC=1", "-api", "LargeFileSupport=1", *self.TAGS, *paths]
        try:
            raw = self._run(args, self.TIMEOUT_BASE + self.TIMEOUT_PER_FILE * len(paths))
        except (TimeoutError, RuntimeError):
            self._restart()
            if len(paths) == 1:
                self.skipped.append(paths[0])
                print(i18n.t("exiftool non riesce a leggere {path}: lo salto", path=paths[0]), file=sys.stderr, flush=True)
                return {}
            found: dict[str, dict] = {}
            for p in paths:          # isolo il file che blocca
                found.update(self.metadata([p]))
            return found
        try:
            rows = json.loads(raw.decode("utf-8", "replace")) if raw.strip() else []
        except ValueError:
            rows = []
        return {r.get("SourceFile", ""): r for r in rows}

    def close(self) -> None:
        try:
            if self.p.stdin:
                self.p.stdin.write(b"-stay_open\nFalse\n")
                self.p.stdin.flush()
            self.p.wait(timeout=5)
        except Exception:
            self.p.kill()


# --------------------------------------------------------------------------- date

_EXIF_DATE = re.compile(r"^(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2}):(\d{2})")
_NAME_PATTERNS = [
    # (regex, orario nel nome in UTC?)
    (re.compile(r"PXL_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})"), True),
    (re.compile(r"(?:IMG|VID|PANO|MVIMG|BURST)_(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})"), False),
    (re.compile(r"Screenshot_(\d{4})-(\d{2})-(\d{2})-(\d{2})-(\d{2})-(\d{2})"), False),
    (re.compile(r"Screenshot_(\d{4})(\d{2})(\d{2})[-_](\d{2})(\d{2})(\d{2})"), False),
    (re.compile(r"(?:^|[^\d])(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})(?:[^\d]|$)"), False),
    (re.compile(r"(?:IMG|VID)-(\d{4})(\d{2})(\d{2})-WA\d+()()()"), False),
]
_FOLDER_MONTH = re.compile(r"(?:^|/)(\d{4})-(\d{2})(?:/|$)")
_MAX_YEAR = datetime.now().year + 1


def _valid(dt: datetime | None) -> datetime | None:
    return dt if dt and 1995 <= dt.year <= _MAX_YEAR else None


def parse_exif_date(value) -> datetime | None:
    """'YYYY:MM:DD HH:MM:SS[+HH:MM]' -> ora locale naive (quella scritta dalla fotocamera)."""
    if not isinstance(value, str):
        return None
    m = _EXIF_DATE.match(value)
    if not m:
        return None
    try:
        return _valid(datetime(*map(int, m.groups())))
    except ValueError:
        return None


def _utc_to_local(dt: datetime, lat: float | None, lon: float | None) -> datetime:
    """Un orario UTC diventa l'ora locale del luogo dello scatto (dalle coordinate, offline);
    senza coordinate, l'ora locale del Mac."""
    utc = dt.replace(tzinfo=timezone.utc)
    if lat is not None and lon is not None:
        from . import geo
        name = geo.timezone_at(lat, lon)
        if name:
            try:
                return utc.astimezone(ZoneInfo(name)).replace(tzinfo=None)
            except (ZoneInfoNotFoundError, ValueError):
                pass
    return utc.astimezone().replace(tzinfo=None)


def date_from_name(name: str, lat: float | None = None, lon: float | None = None) -> datetime | None:
    """Data dal nome del file. Alcuni nomi (PXL_ del Pixel) hanno l'orario in UTC: lo porto all'ora
    del posto dove è stata scattata la foto, se ci sono le coordinate."""
    for rx, is_utc in _NAME_PATTERNS:
        m = rx.search(name)
        if not m:
            continue
        y, mo, d, h, mi, s = (int(g) if g else 0 for g in m.groups())
        if not m.group(4):
            h = 12  # solo la data (WhatsApp): mezzogiorno
        try:
            dt = datetime(y, mo, d, h, mi, s)
        except ValueError:
            continue
        if is_utc:
            dt = _utc_to_local(dt, lat, lon)
        if _valid(dt):
            return dt
    return None


def gps(meta: dict) -> tuple[float | None, float | None]:
    """Coordinate valide dai metadati, altrimenti (None, None). 0,0 è il "nessuna posizione" di molte fotocamere."""
    lat, lon = _num(meta.get("GPSLatitude")), _num(meta.get("GPSLongitude"))
    if lat is None or lon is None or (abs(lat) < 1e-6 and abs(lon) < 1e-6) or abs(lat) > 90 or abs(lon) > 180:
        return None, None
    return lat, lon


def best_date(meta: dict, name: str, folder: str, mtime: float) -> tuple[datetime, str]:
    for tag in ("DateTimeOriginal", "CreateDate"):
        dt = parse_exif_date(meta.get(tag))
        if dt:
            return dt, "exif"
    dt = date_from_name(name, *gps(meta))
    if dt:
        return dt, "name"
    mt = datetime.fromtimestamp(mtime)
    m = _FOLDER_MONTH.search(folder)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12 and (mt.year, mt.month) != (y, mo):
            # il file è stato copiato/modificato dopo: fidati della cartella AAAA-MM
            return datetime(y, mo, 1, 12, 0, 0), "folder"
    return mt, "mtime"


def to_ts(dt: datetime) -> int:
    return int(dt.replace(tzinfo=timezone.utc).timestamp())


# --------------------------------------------------------------------------- nomi e pile

_STEM = re.compile(r"^(?P<base>.*?)(?P<tags>(?:\.[A-Z][A-Z_]*(?:-\d+)?)*)(?P<ver>~\d+)?$")


def version_labels(rows: list) -> list[tuple[int, str]]:
    """Ordine (originale, poi effetti e modifiche, il RAW per ultimo) e nome di ogni versione. Nomi chiari per le versioni di uno stesso scatto, dalle convenzioni dei nomi di file:
    "Originale", "Modificata" (copie ~2, ~3 di Google Foto), "RAW", "Lunga esposizione" / "Senza effetto"
    (COVER/ORIGINAL del Pixel). Se due versioni avrebbero lo stesso nome si aggiunge il formato (PNG, JPG)."""
    out = []
    for r in rows:
        stem, _, ext = r["name"].rpartition(".")
        m = _STEM.match(stem)
        tags = (m.group("tags") if m else "").upper()
        ver = m.group("ver") if m else None
        if ext.lower() in config.RAW_EXT:
            lab, order = "RAW", 4
        elif ver:
            n = int(ver[1:])
            lab, order = i18n.t("Modificata") + (f" {n - 1}" if n > 2 else ""), 3
        elif "COVER" in tags and "LONG_EXPOSURE" in tags:
            lab, order = i18n.t("Lunga esposizione"), 1
        elif "ORIGINAL" in tags and "LONG_EXPOSURE" in tags:
            lab, order = i18n.t("Senza effetto"), 2
        else:
            lab, order = i18n.t("Originale"), 0
        out.append((order, lab))
    for order, lab in set(out):
        same = [i for i, x in enumerate(out) if x[1] == lab]
        if len(same) > 1:
            for k, i in enumerate(same):
                ext = rows[i]["name"].rpartition(".")[2].upper()
                exts = {rows[j]["name"].rpartition(".")[2].upper() for j in same}
                out[i] = (order, f"{lab} · {ext}" if len(exts) == len(same) else f"{lab} {k + 1}")
    return out


def classify(name: str, folder: str) -> dict:
    """Ricava chiave di pila, priorità e sottotipo dal nome (convenzioni Pixel/Olympus)."""
    stem, _, ext = name.rpartition(".")
    ext = ext.lower()
    stem = re.sub(r"\.vr$", ".VR", stem)  # PANO_xxx.vr.jpg
    m = _STEM.match(stem)
    base = m.group("base") if m else stem
    tags = (m.group("tags") if m else "").upper()
    ver = m.group("ver") if m else None

    kind = "video" if ext in config.VIDEO_EXT else "raw" if ext in config.RAW_EXT else "image"
    if ver:
        prio = 0 - int(ver[1:]) / 100
    elif "COVER" in tags:
        prio = 1
    elif kind == "raw":
        prio = 8
    elif "ORIGINAL" in tags:
        prio = 5
    else:
        prio = 2

    low = name.lower()
    sub = None
    if ".VR" in tags or low.startswith("pano_"):
        sub = "pano360" if ".VR" in tags else "pano"
    elif ".PANO" in tags:
        sub = "pano"
    elif ".PORTRAIT" in tags:
        sub = "portrait"
    elif ".NIGHT" in tags:
        sub = "night"
    elif ".MACRO" in tags:
        sub = "macro"
    elif ".LONG_EXPOSURE" in tags:
        sub = "long_exposure"
    elif ".MP" in tags or ".MV" in tags or low.startswith("mvimg"):
        sub = "motion"
    elif low.startswith("screenshot") or "screenshot" in folder.lower():
        sub = "screenshot"
    elif re.search(r"-wa\d+", low):
        sub = "whatsapp"

    key = f"{folder}/{base.lower()}" + ("|v" if kind == "video" else "")
    return {"kind": kind, "ext": ext, "stack_key": key, "prio": prio, "subtype": sub}


# --------------------------------------------------------------------------- scansione

def walk_library(root: Path, excluded: list[str] | None = None):
    """Genera (relpath, size, mtime) per ogni file multimediale. Non scrive nulla.

    `excluded`: cartelle relative a root da saltare del tutto (non vengono nemmeno aperte).
    """
    excluded = excluded or []
    stack = [root]
    while stack:
        d = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            n = e.name
            if n.startswith(".") or n.startswith("$"):
                continue
            try:
                if e.is_dir(follow_symlinks=False):
                    if excluded and config.is_excluded(Path(e.path).relative_to(root).as_posix(), excluded):
                        continue
                    stack.append(Path(e.path))
                elif e.is_file(follow_symlinks=False):
                    ext = n.rpartition(".")[2].lower()
                    if ext in config.MEDIA_EXT:
                        st = e.stat()
                        yield Path(e.path).relative_to(root).as_posix(), st.st_size, st.st_mtime
            except OSError:
                continue


def scan_files(progress: Progress | None = None) -> dict:
    """Allinea la tabella assets ai file presenti sul disco."""
    root = config.library_root()
    if not config.library_online():
        raise RuntimeError(i18n.t("Libreria non raggiungibile: {root}", root=root))
    con = db.connect()
    purged = purge_excluded()
    excluded = config.excluded_dirs()
    known = {r["path"]: r for r in con.execute("SELECT id, path, size, mtime, missing FROM assets")}
    seen: set[str] = set()
    added = changed = 0
    new_rows = []
    for i, (rel, size, mtime) in enumerate(walk_library(root, excluded)):
        seen.add(rel)
        row = known.get(rel)
        if row is None:
            folder, _, name = rel.rpartition("/")
            c = classify(name, folder)
            new_rows.append((rel, folder, name, c["ext"], c["kind"], size, mtime, c["stack_key"], c["subtype"]))
            added += 1
        elif row["size"] != size or abs(row["mtime"] - mtime) > 2:
            con.execute(
                "UPDATE assets SET size=?, mtime=?, missing=0, meta_done=0, geo_done=0, thumb_done=0,"
                " clip_done=0, faces_done=0, hash=NULL, error=NULL WHERE id=?", (size, mtime, row["id"]))
            changed += 1
        elif row["missing"]:
            con.execute("UPDATE assets SET missing=0 WHERE id=?", (row["id"],))
        if progress and i % 500 == 0:
            progress(i, 0, rel)
    con.executemany(
        "INSERT INTO assets(path, folder, name, ext, kind, size, mtime, stack_key, subtype)"
        " VALUES(?,?,?,?,?,?,?,?,?)", new_rows)

    # File spariti: se riappaiono altrove con stesso nome e dimensione, è uno spostamento.
    gone = [r for p, r in known.items() if p not in seen and not r["missing"]]
    moved = 0
    for r in gone:
        name = r["path"].rpartition("/")[2]
        twin = con.execute(
            "SELECT id, path, folder, stack_key FROM assets WHERE name=? AND size=? AND id!=? AND meta_done=0"
            " AND added_at >= datetime('now','-1 hour') LIMIT 1", (name, r["size"], r["id"])).fetchone()
        if twin and twin["path"] in seen:
            con.execute("DELETE FROM assets WHERE id=?", (twin["id"],))
            con.execute("UPDATE assets SET path=?, folder=?, stack_key=?, missing=0 WHERE id=?",
                        (twin["path"], twin["folder"], twin["stack_key"], r["id"]))
            moved += 1
        else:
            con.execute("UPDATE assets SET missing=1 WHERE id=?", (r["id"],))
    con.commit()
    return {"added": added - moved, "changed": changed, "missing": len(gone) - moved, "moved": moved,
            "total": len(seen), "excluded": purged}


def check_presence(ids: list[int] | None = None) -> int:
    """File cancellati o spostati a mano dal disco dopo l'ultima indicizzazione: li segna come mancanti
    (solo nel database dell'app; sul disco non si tocca nulla). Senza `ids` controlla tutta la libreria.
    Non fa nulla se il disco non è collegato: un disco staccato non vuol dire file cancellati."""
    if not config.library_online():
        return 0
    root = config.library_root()
    con = db.connect()
    q = "SELECT id, path FROM assets WHERE missing=0"
    rows = con.execute(q).fetchall() if ids is None else con.execute(
        q + f" AND id IN ({','.join('?' * len(ids))})", ids).fetchall()
    gone = [r["id"] for r in rows if not (root / r["path"]).exists()]
    if not gone or not config.library_online():   # ricontrollo: il disco potrebbe essersi staccato durante il giro
        return 0
    con.executemany("UPDATE assets SET missing=1 WHERE id=?", [(i,) for i in gone])
    con.commit()
    rebuild_stacks()   # se sparisce la versione principale di uno scatto, ne diventa principale un'altra
    return len(gone)


def purge_excluded() -> int:
    """Toglie dall'indice ciò che sta nelle cartelle escluse: righe del database, miniature,
    anteprime e volti salvati sul Mac. I file sul disco non vengono toccati."""
    excluded = config.excluded_dirs()
    if not excluded:
        return 0
    con = db.connect()
    rows = [r for r in con.execute("SELECT id, folder FROM assets") if config.is_excluded(r["folder"], excluded)]
    if not rows:
        return 0
    ids = [r["id"] for r in rows]
    for s in range(0, len(ids), 500):
        chunk = ids[s:s + 500]
        q = ",".join("?" * len(chunk))
        for f in con.execute(f"SELECT id FROM faces WHERE asset_id IN ({q})", chunk).fetchall():
            config.shard(config.FACE_DIR, f["id"], "webp").unlink(missing_ok=True)
        con.execute(f"DELETE FROM assets WHERE id IN ({q})", chunk)  # a cascata: volti, vettori, album
    con.commit()
    for i in ids:
        config.shard(config.THUMB_DIR, i, "webp").unlink(missing_ok=True)
        config.shard(config.PREVIEW_DIR, i, "jpg").unlink(missing_ok=True)
        config.shard(config.MOTION_DIR, i, "mp4").unlink(missing_ok=True)
        config.shard(config.MOTION_DIR, i, "play.mp4").unlink(missing_ok=True)
    rebuild_stacks()
    from . import people
    people.refresh_covers()
    return len(ids)


def _num(v, cast=float):
    try:
        return cast(v)
    except (TypeError, ValueError):
        return None


def read_metadata(progress: Progress | None = None, should_stop: Callable[[], bool] = lambda: False) -> int:
    """Legge EXIF/QuickTime per i file non ancora analizzati."""
    con = db.connect()
    root = config.library_root()
    rows = con.execute(
        "SELECT id, path, folder, name, kind, mtime FROM assets WHERE meta_done=0 AND missing=0 ORDER BY path").fetchall()
    if not rows:
        return 0
    et = ExifTool()
    done = 0
    try:
        for start in range(0, len(rows), 100):
            if should_stop():
                break
            batch = rows[start:start + 100]
            metas = et.metadata(root / r["path"] for r in batch)
            for r in batch:
                m = metas.get(str(root / r["path"]), {})
                dt, src = best_date(m, r["name"], r["folder"], r["mtime"])
                w, h = _num(m.get("ImageWidth"), int), _num(m.get("ImageHeight"), int)
                if w and h and (m.get("Orientation") in (5, 6, 7, 8) or m.get("Rotation") in (90, 270)):
                    w, h = h, w
                lat, lon = gps(m)
                is_motion = 1 if (m.get("MotionPhoto") or m.get("MicroVideo")) and r["kind"] == "image" else 0
                pano360 = str(m.get("ProjectionType", "")).lower() == "equirectangular"
                con.execute(
                    "UPDATE assets SET taken_at=?, taken_ts=?, taken_src=?, width=?, height=?, duration=?,"
                    " lat=?, lon=?, alt=?, make=?, model=?, lens=?, iso=?, fnumber=?, exposure=?, focal=?,"
                    " is_motion=?, subtype=CASE WHEN ? THEN 'pano360' WHEN ? AND subtype IS NULL THEN 'motion' ELSE subtype END,"
                    " meta_done=1 WHERE id=?",
                    (dt.strftime("%Y-%m-%dT%H:%M:%S"), to_ts(dt), src, w, h, _num(m.get("Duration")),
                     lat, lon, _num(m.get("GPSAltitude")) if lat is not None else None,
                     _str(m.get("Make")), _str(m.get("Model")), _str(m.get("LensModel")),
                     _num(m.get("ISO"), int), _num(m.get("FNumber")), _num(m.get("ExposureTime")),
                     _num(m.get("FocalLength")), is_motion, pano360, is_motion, r["id"]))
            con.commit()
            done += len(batch)
            if progress:
                progress(done, len(rows), batch[-1]["path"])
    finally:
        et.close()
    return done


def _str(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def rebuild_stacks() -> None:
    """Raggruppa varianti dello stesso scatto (RAW+JPG, modificata, COVER/ORIGINAL)."""
    con = db.connect()
    rows = con.execute(
        f"SELECT id, name, folder, stack_key FROM assets WHERE {db.VISIBLE} ORDER BY stack_key").fetchall()
    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(r["stack_key"], []).append(r)
    updates = []
    for members in groups.values():
        if len(members) == 1:
            updates.append((1, 1, members[0]["id"]))
            continue
        ranked = sorted(members, key=lambda r: (classify(r["name"], r["folder"])["prio"], r["name"]))
        for i, r in enumerate(ranked):
            updates.append((1 if i == 0 else 0, len(ranked), r["id"]))
    con.executemany("UPDATE assets SET stack_primary=?, stack_count=? WHERE id=?", updates)
    con.execute("UPDATE assets SET stack_primary=0 WHERE NOT (hidden=0 AND missing=0)")
    con.commit()


if __name__ == "__main__":
    db.init()
    t = time.time()
    print(scan_files())
    print("scan", round(time.time() - t, 1), "s")
