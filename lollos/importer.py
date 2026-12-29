"""Import di foto nuove nella libreria, dal telefono Android (via USB/adb) o da una cartella.

Regole di sicurezza:
- la sorgente non viene mai modificata né svuotata;
- nella libreria si aggiungono solo file nuovi: nessun file esistente viene sovrascritto,
  rinominato o cancellato;
- ogni file viene copiato in una cartella di appoggio e controllato: dimensione e impronta MD5
  della copia devono coincidere con quelle dell'originale (calcolata sul telefono o sulla cartella
  di origine); solo dopo viene spostato nella sua cartella AAAA/AAAA-MM. Se non coincidono si
  riprova una volta, poi il file viene lasciato fuori e segnalato tra gli errori;
- prima di copiare si costruisce un piano che l'utente rivede e conferma.
"""
from __future__ import annotations

import hashlib
import os
import re
import shlex
import shutil
import subprocess
import time
import uuid
from datetime import datetime
from pathlib import Path

from . import config, db, jobs, scanner
from .i18n import t

ANDROID_GROUPS = {
    "camera": {"label": "Fotocamera", "dirs": ["/sdcard/DCIM/Camera"]},
    "screenshots": {"label": "Screenshot", "dirs": ["/sdcard/Pictures/Screenshots", "/sdcard/DCIM/Screenshots"]},
    "whatsapp": {"label": "WhatsApp", "dirs": [
        "/sdcard/Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Images",
        "/sdcard/Android/media/com.whatsapp/WhatsApp/Media/WhatsApp Video"]},
    "other": {"label": "Altre cartelle (Pictures, Movies, Download)", "dirs": [
        "/sdcard/Pictures", "/sdcard/Movies", "/sdcard/Download", "/sdcard/DCIM"]},
}

_plans: dict[str, dict] = {}


# --------------------------------------------------------------------------- adb

def _adb(*args: str, serial: str | None = None, timeout: int = 120) -> subprocess.CompletedProcess:
    exe = config.tool("adb")
    if not exe:
        raise RuntimeError(t("adb non trovato. Installalo con: brew install android-platform-tools"))
    cmd = [exe] + (["-s", serial] if serial else []) + list(args)
    return subprocess.run(cmd, capture_output=True, timeout=timeout)


def devices() -> list[dict]:
    if not config.tool("adb"):
        return []
    try:
        out = _adb("devices", "-l", timeout=15).stdout.decode("utf-8", "replace")
    except (subprocess.TimeoutExpired, RuntimeError):
        return []
    found = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 2:
            continue
        info = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
        found.append({"serial": parts[0], "state": parts[1],
                      "model": info.get("model", "").replace("_", " ") or parts[0]})
    return found


def _android_list(serial: str, dirs: list[str], exclude: list[str]) -> list[tuple[str, int, float]]:
    files = []
    for d in dirs:
        q = shlex.quote(d)
        r = _adb("shell", f"find {q} -type f -exec stat -c '%s|%Y|%n' {{}} + 2>/dev/null", serial=serial, timeout=300)
        for line in r.stdout.decode("utf-8", "replace").splitlines():
            parts = line.strip().split("|", 2)
            if len(parts) != 3 or not parts[0].isdigit():
                continue
            path = parts[2]
            if any(path.startswith(e.rstrip("/") + "/") for e in exclude):
                continue
            files.append((path, int(parts[0]), float(parts[1])))
    return files


# --------------------------------------------------------------------------- impronte (MD5)

MD5_BATCH = 25  # file per comando sul telefono: righe di comando corte anche con percorsi lunghi


def _md5_local(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(4 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _md5_phone(serial: str, paths: list[str]) -> dict[str, str]:
    """Impronte MD5 calcolate dal telefono stesso (comando md5sum di Android): {percorso: md5}."""
    if not paths:
        return {}
    r = _adb("shell", "md5sum " + " ".join(shlex.quote(x) for x in paths), serial=serial, timeout=1800)
    out = {}
    for line in r.stdout.decode("utf-8", "replace").splitlines():
        digest, _, path = line.strip().partition("  ")
        if len(digest) == 32 and path:
            out[path] = digest.lower()
    return out


def _check_md5_available(serial: str) -> None:
    r = _adb("shell", "echo -n lollos | md5sum", serial=serial, timeout=30)
    if r.returncode != 0 or not r.stdout.decode("utf-8", "replace").strip().startswith(hashlib.md5(b"lollos").hexdigest()):
        raise RuntimeError(t("Il telefono non sa calcolare le impronte MD5: copia annullata, nessun file scritto"))


# --------------------------------------------------------------------------- piano

class _LibraryIndex:
    """Cosa c'è già in libreria: per nome+dimensione e, se serve, per contenuto."""

    def __init__(self) -> None:
        self.names: set[tuple[str, int]] = set()
        self.by_size: dict[int, list[tuple[str, str | None]]] = {}
        for r in db.connect().execute("SELECT name, size, hash FROM assets WHERE missing=0"):
            self.names.add((r["name"].lower(), r["size"]))
            self.by_size.setdefault(r["size"], []).append((r["name"].lower(), r["hash"]))

    def has(self, name: str, size: int, local_path: str | None = None) -> bool:
        if (name.lower(), size) in self.names:
            return True
        same_size = self.by_size.get(size)
        if not same_size:
            return False
        # stesso contenuto sotto un altro nome (es. "foto (2).jpg" creato da un import precedente)
        stem, _, ext = name.lower().rpartition(".")
        if any(re.fullmatch(re.escape(stem) + r" \(\d+\)\." + re.escape(ext), n) for n, _ in same_size):
            return True
        if local_path:
            from . import media
            try:
                digest = media.file_hash(Path(local_path))
            except OSError:
                return False
            return any(h == digest for _, h in same_size)
        return False


def _usable(name: str) -> bool:
    if name.startswith(".") or "/." in name:
        return False  # .trashed-*, .pending-*, .thumbnails
    return name.rpartition(".")[2].lower() in config.MEDIA_EXT


def suggestions() -> list[dict]:
    """Cartelle probabili da cui importare: schede SD e dispositivi montati con una cartella DCIM."""
    out = []
    root = config.library_root()
    try:
        for v in Path("/Volumes").iterdir():
            dcim = v / "DCIM"
            if dcim.is_dir() and not str(root).startswith(str(v) + "/"):
                out.append({"path": str(dcim), "label": t("{name} (scheda/fotocamera)", name=v.name)})
    except OSError:
        pass
    for p, label in ((Path.home() / "Downloads", t("Download")), (Path.home() / "Pictures", t("Immagini")),
                     (Path.home() / "Desktop", t("Scrivania"))):
        if p.is_dir():
            out.append({"path": str(p), "label": label})
    return out


def make_plan(source: dict, since: str | None = None) -> dict:
    """Confronta la sorgente con la libreria e decide dove andrebbe ogni file nuovo. Non copia nulla."""
    root = config.library_root()
    if not config.library_online():
        raise RuntimeError(t("Collega prima l'hard disk con la libreria"))
    known = _LibraryIndex()
    since_dt = datetime.fromisoformat(since) if since else None
    raw: list[dict] = []

    if source["type"] == "adb":
        serial = source["serial"]
        state = next((d["state"] for d in devices() if d["serial"] == serial), None)
        if state != "device":
            raise RuntimeError(t("Telefono non pronto: sbloccalo e autorizza il debug USB quando compare la richiesta"))
        groups = source.get("groups") or ["camera"]
        specific = [d for g, v in ANDROID_GROUPS.items() if g != "other" for d in v["dirs"]]
        for g in groups:
            exclude = specific if g == "other" else []
            for path, size, mtime in _android_list(serial, ANDROID_GROUPS[g]["dirs"], exclude):
                name = path.rpartition("/")[2]
                rel = path[len("/sdcard/"):] if path.startswith("/sdcard/") else path
                if not _usable(rel) or size == 0:
                    continue
                dt = scanner.date_from_name(name)
                raw.append({"src": path, "name": name, "size": size, "mtime": mtime,
                            "date": dt or datetime.fromtimestamp(mtime), "group": g})
        label = next((d["model"] for d in devices() if d["serial"] == serial), serial)
    elif source["type"] == "folder":
        src_root = Path(source["path"]).expanduser()
        if not src_root.is_dir():
            raise RuntimeError(t("Cartella non trovata: {path}", path=src_root))
        try:
            src_root.resolve().relative_to(root.resolve())
            raise RuntimeError(t("La cartella scelta è dentro la libreria: non c'è nulla da importare"))
        except ValueError:
            pass
        files = [(src_root / rel, size, mtime) for rel, size, mtime in scanner.walk_library(src_root)]
        et = scanner.ExifTool()
        try:
            for s in range(0, len(files), 100):
                batch = files[s:s + 100]
                metas = et.metadata(p for p, _, _ in batch)
                for p, size, mtime in batch:
                    dt, _ = scanner.best_date(metas.get(str(p), {}), p.name, "", mtime)
                    raw.append({"src": str(p), "name": p.name, "size": size, "mtime": mtime, "date": dt, "group": "folder"})
        finally:
            et.close()
        label = str(src_root)
    else:
        raise RuntimeError(t("Sorgente sconosciuta"))

    items, taken_dest = [], set()
    for it in sorted(raw, key=lambda x: (x["date"], x["name"])):
        dt: datetime = it["date"]
        if since_dt and dt < since_dt:
            continue
        month = f"{dt.year:04d}-{dt.month:02d}"
        dest_rel = f"{dt.year:04d}/{month}/{it['name']}"
        status = "new"
        if known.has(it["name"], it["size"], it["src"] if source["type"] == "folder" else None):
            status = "present"
        else:
            dest = root / dest_rel
            if dest.exists() or dest_rel.lower() in taken_dest:
                same = dest.exists() and dest.stat().st_size == it["size"]
                if same:
                    status = "present"
                else:
                    # stesso nome ma contenuto diverso: nuovo nome, mai sovrascrivere
                    stem, dot, ext = it["name"].rpartition(".")
                    n = 2
                    while True:
                        dest_rel = f"{dt.year:04d}/{month}/{stem} ({n}){dot}{ext}"
                        if not (root / dest_rel).exists() and dest_rel.lower() not in taken_dest:
                            break
                        n += 1
                    status = "renamed"
        if status != "present":
            taken_dest.add(dest_rel.lower())
        items.append({**it, "date": dt.strftime("%Y-%m-%dT%H:%M:%S"), "month": month, "dest": dest_rel, "status": status})

    plan = {"id": uuid.uuid4().hex, "source": source, "label": label, "root": str(root), "items": items,
            "created": time.time()}
    _plans.clear()  # un piano alla volta
    _plans[plan["id"]] = plan
    return summary(plan)


def summary(plan: dict) -> dict:
    months: dict[str, dict] = {}
    present = 0
    for it in plan["items"]:
        if it["status"] == "present":
            present += 1
            continue
        m = months.setdefault(it["month"], {"month": it["month"], "count": 0, "bytes": 0, "videos": 0,
                                           "renamed": 0, "first": it["date"], "last": it["date"], "examples": []})
        m["count"] += 1
        m["bytes"] += it["size"]
        m["last"] = it["date"]
        if it["name"].rpartition(".")[2].lower() in config.VIDEO_EXT:
            m["videos"] += 1
        if it["status"] == "renamed":
            m["renamed"] += 1
        if len(m["examples"]) < 4:
            m["examples"].append(it["name"])
    new = [it for it in plan["items"] if it["status"] != "present"]
    usage = shutil.disk_usage(plan["root"])
    return {"id": plan["id"], "label": plan["label"], "root": plan["root"], "found": len(plan["items"]),
            "present": present, "new": len(new), "bytes": sum(i["size"] for i in new),
            "free": usage.free, "months": sorted(months.values(), key=lambda m: m["month"])}


# --------------------------------------------------------------------------- esecuzione

def run_plan(plan_id: str, months: list[str] | None, then_index: bool = True) -> bool:
    plan = _plans.get(plan_id)
    if not plan:
        raise RuntimeError(t("Piano scaduto: ripeti l'analisi"))
    return jobs.job.start("import", lambda j: _execute(j, plan, months, then_index))


def _execute(j: jobs.Job, plan: dict, months: list[str] | None, then_index: bool) -> dict:
    root = Path(plan["root"])
    if not config.library_online():
        raise RuntimeError(t("Hard disk non collegato"))
    todo = [it for it in plan["items"] if it["status"] != "present" and (not months or it["month"] in months)]
    total = sum(it["size"] for it in todo)
    if total > shutil.disk_usage(root).free - 512 * 1024 * 1024:
        raise RuntimeError(t("Spazio insufficiente sul disco di destinazione"))
    is_adb = plan["source"]["type"] == "adb"
    serial = plan["source"].get("serial")
    if is_adb:
        _check_md5_available(serial)  # senza verifica non si copia nulla
    tmp_dir = root / config.IMPORT_TMP_DIRNAME
    tmp_dir.mkdir(exist_ok=True)
    j.phase("copy", t("Copio e verifico {n} file…", n=len(todo)), total)
    copied = skipped = failed = verified = 0
    done_bytes = 0

    def fetch(it: dict, tmp: Path) -> None:
        tmp.unlink(missing_ok=True)
        if is_adb:
            r = _adb("pull", "-a", it["src"], str(tmp), serial=serial, timeout=3600)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.decode("utf-8", "replace")[-200:] or t("adb pull fallito"))
        else:
            shutil.copy2(it["src"], tmp)

    try:
        for start in range(0, len(todo), MD5_BATCH):
            if j.stopped():
                break
            batch = todo[start:start + MD5_BATCH]
            # impronte degli originali: sul telefono le calcola il telefono, per una cartella le calcolo io
            if is_adb:
                try:
                    expected = _md5_phone(serial, [it["src"] for it in batch])
                except Exception as e:  # noqa: BLE001
                    expected = {}
                    j.error(t("impronte dal telefono"), e)
            else:
                expected = {}
                for it in batch:
                    try:
                        expected[it["src"]] = _md5_local(Path(it["src"]))
                    except OSError as e:
                        j.error(it["name"], e)
            for it in batch:
                if j.stopped():
                    break
                dest = root / it["dest"]
                tmp = tmp_dir / f"{uuid.uuid4().hex[:8]}-{it['name']}"
                try:
                    if dest.exists():
                        skipped += 1  # comparso nel frattempo: non si sovrascrive mai
                        continue
                    want = expected.get(it["src"])
                    if not want:
                        raise RuntimeError(t("impronta dell'originale non disponibile: file non copiato"))
                    for attempt in (1, 2):  # se la copia non torna identica riprovo una volta
                        fetch(it, tmp)
                        if tmp.stat().st_size == it["size"] and _md5_local(tmp) == want:
                            break
                        if attempt == 2:
                            raise RuntimeError(t("la copia non è identica all'originale (dimensione o impronta MD5 diverse, anche al secondo tentativo): file lasciato fuori"))
                    verified += 1
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    if dest.exists():
                        skipped += 1
                        continue
                    os.rename(tmp, dest)  # stessa cartella di disco: istantaneo; la destinazione è stata controllata sopra
                    copied += 1
                except Exception as e:  # noqa: BLE001
                    failed += 1
                    j.error(it["name"], e)
                    if not config.library_online():
                        raise RuntimeError(t("Il disco è stato scollegato durante la copia")) from e
                finally:
                    tmp.unlink(missing_ok=True)
                    done_bytes += it["size"]
                    j.progress(done_bytes, None, it["dest"])
    finally:
        try:
            tmp_dir.rmdir()  # solo se vuota
        except OSError:
            pass
    result = {"copied": copied, "skipped": skipped, "failed": failed, "verified": verified, "bytes": done_bytes}
    _plans.pop(plan["id"], None)
    if then_index and copied and not j.stopped():
        result["index"] = jobs.run_index(j)
    return result
