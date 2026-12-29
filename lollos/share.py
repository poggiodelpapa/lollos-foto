"""Condivisione: zip degli originali in Download, poi invio con SwissTransfer in una finestra di Lollos.

Gli originali sull'hard disk vengono solo letti. Lo zip viene scritto prima con un nome provvisorio
(".part") e rinominato solo a lavoro finito, così in Download non resta mai uno zip a metà.
I file entrano così come sono (con la data e la posizione dello scatto).
L'invio lo fa l'utente nella finestra di SwissTransfer (lollos/swisswin.py, processo separato): quando la
pagina mostra il link, la finestra lo comunica qui e il link viene salvato nella tabella `shares`.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from datetime import datetime
from pathlib import Path

from . import config, db
from .i18n import t

DOWNLOADS = Path.home() / "Downloads"
SITE = "https://www.swisstransfer.com/"
# limite di SwissTransfer per invio (FAQ di Infomaniak, ottobre 2026: "fino a 50 GB"). In byte decimali,
# il valore più prudente: meglio avvisare un poco prima che scoprirlo a metà caricamento.
SWISS_LIMIT = 50 * 10 ** 9
SWISS_LIMIT_LABEL = "50 GB"   # come lo scrive SwissTransfer (l'app mostra i byte in unità da 1024)
_CHUNK = 4 << 20

_lock = threading.Lock()
_state: dict = {"running": False}


def _rows(ids: list[int]) -> list:
    if not ids:
        return []
    con = db.connect()
    rows = []
    for i in range(0, len(ids), 500):
        part = ids[i:i + 500]
        rows += con.execute(f"SELECT id, path, name, size, mtime, taken_ts FROM assets WHERE missing=0 AND id IN"
                            f" ({','.join('?' * len(part))})", part).fetchall()
    return sorted(rows, key=lambda r: (r["taken_ts"] or 0, r["name"]))


def summary(ids: list[int]) -> dict:
    rows = _rows(ids)
    need = sum(r["size"] or 0 for r in rows)
    try:
        free = shutil.disk_usage(DOWNLOADS).free
    except OSError:
        free = None
    return {"count": len(rows), "bytes": need, "free": free, "online": config.library_online(), "window": window_available(),
            "limit": SWISS_LIMIT, "limit_label": SWISS_LIMIT_LABEL}


def _safe_name(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", name or "").strip(" .")
    return re.sub(r"\s+", " ", name)[:80] or t("Foto")


def _free_path(base: str) -> Path:
    """Primo nome libero in Download: non sovrascrive mai un file esistente."""
    p, n = DOWNLOADS / f"{base}.zip", 2
    while p.exists() or p.with_name(p.name + ".part").exists():
        p, n = DOWNLOADS / f"{base} ({n}).zip", n + 1
    return p


def _arcname(name: str, used: set[str]) -> str:
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    cand, n = name, 2
    while cand.lower() in used:
        cand, n = f"{stem} ({n}){dot}{ext}", n + 1
    used.add(cand.lower())
    return cand


def _zip_time(r, src: Path) -> tuple:
    ts = r["mtime"] or src.stat().st_mtime
    d = datetime.fromtimestamp(ts)
    return (max(d.year, 1980), d.month, d.day, d.hour, d.minute, d.second)


def start(ids: list[int], name: str) -> dict:
    with _lock:
        if _state.get("running"):
            raise RuntimeError(t("Sto già preparando uno zip"))
        rows = _rows(ids)
        if not rows:
            raise ValueError(t("Nessun elemento da condividere"))
        if not config.library_online():
            raise RuntimeError(t("Collega l'hard disk: servono gli originali"))
        total = sum(r["size"] or 0 for r in rows)
        if shutil.disk_usage(DOWNLOADS).free < total + (200 << 20):
            raise RuntimeError(t("Spazio insufficiente sul Mac per lo zip"))
        out = _free_path(_safe_name(name))
        _state.clear()
        _state.update(running=True, cancel=False, done=0, total=len(rows), bytes_done=0, bytes_total=total,
                      path=str(out), name=out.name, error=None, skipped=[], finished=False,
                      window=None, window_error=None, link=None, share=None, trashed=False)
    threading.Thread(target=_build, args=(rows, out), daemon=True).start()
    return status()


def _build(rows: list, out: Path) -> None:
    part = out.with_name(out.name + ".part")
    root = config.library_root()
    used: set[str] = set()
    try:
        with zipfile.ZipFile(part, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as z:
            for r in rows:
                if _state["cancel"]:
                    break
                src = root / r["path"]
                try:
                    info = zipfile.ZipInfo(_arcname(r["name"], used), _zip_time(r, src))
                    info.compress_type = zipfile.ZIP_STORED
                    info.external_attr = 0o644 << 16
                    with open(src, "rb") as f, z.open(info, "w", force_zip64=True) as dst:
                        while chunk := f.read(_CHUNK):
                            dst.write(chunk)
                            _state["bytes_done"] += len(chunk)
                            if _state["cancel"]:
                                break
                except OSError as e:
                    _state["skipped"].append(f"{r['name']}: {e.strerror or e}")
                _state["done"] += 1
        if _state["cancel"]:
            part.unlink(missing_ok=True)
        else:
            part.replace(out)
            _state["finished"] = True
    except Exception as e:  # noqa: BLE001
        part.unlink(missing_ok=True)
        _state["error"] = str(e)
    finally:
        _state["running"] = False
        _state["ended"] = time.time()


def status() -> dict:
    return {k: v for k, v in _state.items() if k not in ("cancel", "proc")}


def cancel() -> None:
    _state["cancel"] = True


def reveal_and_open_site() -> None:
    """Mostra lo zip nel Finder e apre SwissTransfer nel browser: il caricamento lo fa l'utente."""
    p = Path(_state.get("path") or "")
    if _state.get("finished") and p.exists():
        subprocess.run(["/usr/bin/open", "-R", str(p)], check=False)
    subprocess.run(["/usr/bin/open", SITE], check=False)


def reveal() -> None:
    p = Path(_state.get("path") or "")
    if p.exists():
        subprocess.run(["/usr/bin/open", "-R", str(p)], check=False)


def trash_zip() -> dict:
    """Sposta nel Cestino lo zip appena inviato: è già su SwissTransfer, in Download occuperebbe spazio per sempre.
    Solo lo zip creato da questa condivisione, solo dopo che il link è pronto, e nel Cestino (si può recuperare)."""
    p = Path(_state.get("path") or "")
    if not (_state.get("finished") and _state.get("link")):
        raise RuntimeError(t("Lo zip si può togliere solo dopo l'invio"))
    if not p.exists():
        _state["trashed"] = True
        return status()
    if p.parent != DOWNLOADS or p.suffix != ".zip":
        raise RuntimeError(t("Zip non riconosciuto"))
    import Foundation
    ok, _, err = Foundation.NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
        Foundation.NSURL.fileURLWithPath_(str(p)), None, None)
    if not ok:
        raise RuntimeError(t("Non riesco a spostarlo nel Cestino: {error}", error=err.localizedDescription() if err else "?"))
    _state["trashed"] = True
    return status()


def abort_on_exit() -> None:
    """Chiusura dell'app a metà lavoro: niente zip incompleti lasciati in Download."""
    if _state.get("running"):
        _state["cancel"] = True
        Path(_state["path"] + ".part").unlink(missing_ok=True)
    proc = _state.get("proc")
    if proc and proc.poll() is None:
        proc.terminate()


# --------------------------------------------------------------------------- finestra SwissTransfer

def ensure_table() -> None:
    con = db.connect()
    con.execute("CREATE TABLE IF NOT EXISTS shares(id INTEGER PRIMARY KEY, created_ts INTEGER NOT NULL,"
                " name TEXT, count INTEGER, bytes INTEGER, link TEXT NOT NULL, expires_ts INTEGER, service TEXT)")
    con.commit()


def window_available() -> bool:
    try:
        import webview  # noqa: F401
        return sys.platform == "darwin"
    except ImportError:
        return False


def open_window() -> dict:
    """Apre la finestra "Invia con SwissTransfer" per lo zip appena creato."""
    p = Path(_state.get("path") or "")
    if not _state.get("finished") or not p.exists():
        raise RuntimeError(t("Lo zip non c'è più: crealo di nuovo"))
    proc = _state.get("proc")
    if proc and proc.poll() is None:
        return status()  # già aperta
    if not window_available():
        raise RuntimeError(t("Finestra non disponibile su questo Mac"))
    proc = subprocess.Popen(
        [sys.executable, "-m", "lollos.swisswin", "--zip", str(p), "--name", p.stem, "--count", str(_state["total"])],
        cwd=config.PROJECT_DIR, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    _state.update(proc=proc, window="opening", window_error=None)
    threading.Thread(target=_listen, args=(proc,), daemon=True).start()
    return status()


def _listen(proc: subprocess.Popen) -> None:
    for line in proc.stdout:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        ev = msg.get("event")
        if ev == "open":
            _state["window"] = "open"
        elif ev == "link" and not _state.get("link"):
            _state["link"] = msg["link"]
            _state["share"] = _save(msg["link"], _parse_date(msg.get("expires")))
        elif ev == "error":
            _state["window_error"] = msg.get("message")
    proc.wait()
    if _state.get("proc") is proc:
        _state["window"] = "closed"


# la pagina di SwissTransfer è in italiano o in inglese, come l'app: bastano le prime tre lettere del mese
_MONTHS = {w: i + 1 for names in ("gen feb mar apr mag giu lug ago set ott nov dic", "jan feb mar apr may jun jul aug sep oct nov dec")
           for i, w in enumerate(names.split())}


def _parse_date(text: str | None) -> int | None:
    """La scadenza scritta nella pagina: "18.11.2026", "18 nov 2026", "Nov 18, 2026"."""
    if not text:
        return None
    m = re.search(r"(\d{1,2})[./](\d{1,2})[./](\d{4})", text)
    try:
        if m:
            d = datetime(int(m[3]), int(m[2]), int(m[1]), 23, 59)
        else:
            m = re.search(r"(?:(\d{1,2})\s+([a-z]{3})[a-z]*|([a-z]{3})[a-z]*\.?\s+(\d{1,2}),?)\.?\s+(\d{4})", text.lower())
            if not m or (m[2] or m[3]) not in _MONTHS:
                return None
            d = datetime(int(m[5]), _MONTHS[m[2] or m[3]], int(m[1] or m[4]), 23, 59)
    except ValueError:
        return None
    return int(d.timestamp())


def _save(link: str, expires_ts: int | None) -> dict:
    con = db.connect()
    name = Path(_state.get("path") or "").name
    cur = con.execute("INSERT INTO shares(created_ts, name, count, bytes, link, expires_ts, service) VALUES (?,?,?,?,?,?,?)",
                      (int(time.time()), name, _state.get("total"), _state.get("bytes_total"), link, expires_ts, "SwissTransfer"))
    con.commit()
    return dict(con.execute("SELECT * FROM shares WHERE id=?", (cur.lastrowid,)).fetchone())


def list_shares() -> list[dict]:
    return [dict(r) for r in db.connect().execute("SELECT * FROM shares ORDER BY created_ts DESC")]


def forget(share_id: int) -> None:
    con = db.connect()
    con.execute("DELETE FROM shares WHERE id=?", (share_id,))
    con.commit()
