"""Lavori in background: indicizzazione della libreria (e import, vedi importer.py).

Un solo lavoro alla volta. Lo stato è leggibile dall'interfaccia tramite /api/status.
Tutte le fasi sono riprendibili: se interrompi o scolleghi il disco, alla prossima
esecuzione si riparte da dove si era arrivati.
"""
from __future__ import annotations

import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import numpy as np

from . import config, db, districts, gazetteer, geo, media, ml, ocr, people, scanner, search, tags
from .i18n import t


class Job:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()
        self.state = {"running": False, "kind": None, "phase": None, "label": "", "done": 0, "total": 0,
                      "current": "", "started": None, "phase_started": None, "errors": [], "result": None,
                      "finished": None, "failed": None}

    # -- stato
    def snapshot(self) -> dict:
        with self.lock:
            s = dict(self.state)
            s["errors"] = list(self.state["errors"])[-20:]
            s["error_count"] = len(self.state["errors"])
        if s["running"] and s["total"] and s["done"] and s["phase_started"]:
            rate = s["done"] / max(1e-6, time.time() - s["phase_started"])
            s["eta"] = int((s["total"] - s["done"]) / rate) if rate > 0 else None
        return s

    def phase(self, phase: str, label: str, total: int = 0) -> None:
        with self.lock:
            self.state.update(phase=phase, label=label, done=0, total=total, current="", phase_started=time.time())

    def progress(self, done: int, total: int | None = None, current: str = "") -> None:
        with self.lock:
            self.state["done"] = done
            if total:
                self.state["total"] = total
            self.state["current"] = current

    def error(self, where: str, exc: BaseException | str) -> None:
        with self.lock:
            self.state["errors"].append({"file": where, "error": str(exc)[:300]})

    def stopped(self) -> bool:
        return self.stop_event.is_set()

    # -- esecuzione
    def start(self, kind: str, fn: Callable[["Job"], dict | None]) -> bool:
        with self.lock:
            if self.state["running"]:
                return False
            self.stop_event.clear()
            self.state.update(running=True, kind=kind, phase="start", label=t("Avvio…"), done=0, total=0, current="",
                              started=time.time(), phase_started=time.time(), errors=[], result=None,
                              finished=None, failed=None)

        def run() -> None:
            result, failed = None, None
            try:
                result = fn(self)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                failed = str(e)
            finally:
                search.invalidate()
                with self.lock:
                    self.state.update(running=False, phase=None, result=result, failed=failed,
                                      finished=time.time(), label=t("Interrotto") if self.stopped() else "")

        self.thread = threading.Thread(target=run, name=f"job-{kind}", daemon=True)
        self.thread.start()
        return True

    def stop(self) -> None:
        self.stop_event.set()


job = Job()


# --------------------------------------------------------------------------- indicizzazione

def run_index(j: Job) -> dict:
    db.init()
    result: dict = {}
    sync_model()
    geo.relabel()
    online = config.library_online()
    if not online and not pending_vectors():
        raise RuntimeError(t("Libreria non raggiungibile: {root}", root=config.library_root()))
    if online:
        j.phase("scan", t("Cerco i file sul disco…"))
        result["scan"] = scanner.scan_files(lambda d, t, c: j.progress(d, None, c))
        if j.stopped():
            return result

        todo = db.connect().execute("SELECT COUNT(*) c FROM assets WHERE meta_done=0 AND missing=0").fetchone()["c"]
        j.phase("meta", t("Leggo date, luoghi e dati di scatto…"), todo)
        scanner.read_metadata(lambda d, t, c: j.progress(d, t, c), j.stopped)
        scanner.rebuild_stacks()
        j.phase("geo", t("Riconosco città e paesi…"))
        result["geocoded"] = geo.geocode_pending()
        try:
            result["places"] = gazetteer.build()  # quartieri, stazioni, monumenti vicini alle foto
            gn = gazetteer.assign_districts()  # quartiere più vicino (GeoNames), ovunque
            j.phase("districts", t("Scarico i confini dei quartieri da OpenStreetMap…"))
            # confini veri dove OpenStreetMap li ha; se GeoNames ha appena riassegnato tutto, si riapplicano
            result["districts"] = districts.assign(lambda d, t, c: j.progress(d, t, c), force=bool(gn.get("rebuilt")))
        except Exception as e:  # noqa: BLE001
            j.error(t("luoghi"), e)
        search.invalidate()
        if j.stopped():
            return result

    result["vectors"] = embed_from_thumbs(j)   # non serve il disco: lavora sulle miniature
    if j.stopped() or not online:
        if not j.stopped():
            search.invalidate()
            result["tags"] = tags.retag()
        return result

    result["media"] = process_media(j)
    if j.stopped():
        return result

    try:
        result["ocr"] = ocr.process(j)
    except RuntimeError:
        raise
    except Exception as e:  # noqa: BLE001
        j.error(t("testo"), e)
    if j.stopped():
        return result

    j.phase("tags", t("Assegno le categorie alle foto…"))
    search.invalidate()
    try:
        result["tags"] = tags.retag()
    except Exception as e:  # noqa: BLE001
        j.error(t("categorie"), e)
    j.phase("people", t("Raggruppo i volti in persone…"))
    result["people"] = people.cluster()
    result["weak_groups"] = people.prune_weak()
    db.kv_set("last_index", str(int(time.time())))
    return result


LEGACY_MODEL = "ViT-B-16-SigLIP2__webli"   # modello delle versioni precedenti, quando non era annotato
_VEC_PENDING = f"{db.VISIBLE} AND stack_primary=1 AND thumb_done=1 AND clip_done=0"


def sync_model() -> bool:
    """Se il modello di ricerca è cambiato, i vettori delle foto non valgono più: si ricalcolano."""
    con = db.connect()
    if db.kv_get("clip_model", LEGACY_MODEL) == ml.CLIP_MODEL:
        return False
    con.execute("DELETE FROM embeddings")
    con.execute("UPDATE assets SET clip_done=0 WHERE clip_done=1")
    con.commit()
    db.kv_set("clip_model", ml.CLIP_MODEL)
    search.invalidate()
    return True


def pending_vectors() -> int:
    return db.connect().execute(f"SELECT COUNT(*) c FROM assets WHERE {_VEC_PENDING}").fetchone()["c"]


def embed_from_thumbs(j: Job) -> dict:
    """Vettori di ricerca per le foto che hanno già la miniatura (dopo un cambio di modello)."""
    from PIL import Image
    con = db.connect()
    rows = [r["id"] for r in con.execute(f"SELECT id FROM assets WHERE {_VEC_PENDING} ORDER BY taken_ts DESC")]
    if not rows or not ml.available():
        return {"embedded": 0}
    j.phase("vectors", t("Rianalizzo le foto con il modello di ricerca più preciso…"), len(rows))
    clip, done = ml.clip(), 0
    clip.prepare_visual(len(rows))
    try:
        for n, aid in enumerate(rows, 1):
            if j.stopped():
                break
            try:
                with Image.open(config.shard(config.THUMB_DIR, aid, "webp")) as im:
                    vec = clip.embed_image(im.convert("RGB"))
                con.execute("INSERT OR REPLACE INTO embeddings(asset_id, vec) VALUES(?,?)", (aid, vec.tobytes()))
                con.execute("UPDATE assets SET clip_done=1 WHERE id=?", (aid,))
                done += 1
            except Exception as e:  # noqa: BLE001
                j.error(t("foto {id}", id=aid), e)
                con.execute("UPDATE assets SET clip_done=-1 WHERE id=?", (aid,))
            con.commit()
            if n % 5 == 0:
                j.progress(n)
            if n % 500 == 0:
                search.invalidate()
    finally:
        clip.release_visual()
        search.invalidate()
    j.progress(len(rows))
    return {"embedded": done}


_PENDING = (f"{db.VISIBLE} AND meta_done=1 AND (thumb_done=0 OR"
            " (stack_primary=1 AND thumb_done>=0 AND (clip_done=0 OR faces_done=0)))")


def pending_media() -> int:
    return db.connect().execute(f"SELECT COUNT(*) c FROM assets WHERE {_PENDING}").fetchone()["c"]


def process_media(j: Job) -> dict:
    """Per ogni file: una sola lettura dal disco -> miniatura, impronta, vettore di ricerca, volti."""
    con = db.connect()
    cfg = config.load()
    root = config.library_root()
    rows = con.execute(
        "SELECT id, path, kind, duration, subtype, stack_primary, thumb_done, clip_done, faces_done"
        f" FROM assets WHERE {_PENDING} ORDER BY taken_ts DESC").fetchall()
    use_ml = ml.available()
    if not use_ml:  # modelli non ancora scaricati: per ora solo le miniature
        rows = [r for r in rows if r["thumb_done"] == 0]
    j.phase("media", t("Creo miniature e analizzo le foto…"), len(rows))
    if not rows:
        return {"processed": 0}
    clip, faces = (ml.clip(), ml.faces()) if use_ml else (None, None)
    if clip:
        clip.prepare_visual(sum(1 for r in rows if r["stack_primary"] and r["clip_done"] == 0))
    min_size, stats = cfg["face_min_size"], {"processed": 0, "faces": 0, "errors": 0}

    def load(row):
        im, digest = media.load_base(root / row["path"], row["kind"], row["duration"])
        if row["thumb_done"] != 1:
            media.save_thumb(im, row["id"])
        return im, digest

    loaders = ThreadPoolExecutor(max_workers=3, thread_name_prefix="load")
    workers = ThreadPoolExecutor(max_workers=1, thread_name_prefix="clip")
    queue: deque = deque()
    it = iter(rows)

    def fill() -> None:
        while len(queue) < 6:
            row = next(it, None)
            if row is None:
                return
            queue.append((row, loaders.submit(load, row)))

    try:
        fill()
        n = 0
        while queue and not j.stopped():
            row, fut = queue.popleft()
            fill()
            n += 1
            try:
                im, digest = fut.result()
            except Exception as e:  # noqa: BLE001
                if not config.library_online():
                    raise RuntimeError(t("Il disco è stato scollegato durante l'indicizzazione")) from e
                j.error(row["path"], e)
                stats["errors"] += 1
                con.execute("UPDATE assets SET thumb_done=-1, error=? WHERE id=?", (str(e)[:300], row["id"]))
                con.commit()
                j.progress(n, None, row["path"])
                continue

            want_ml = use_ml and row["stack_primary"]
            want_clip = want_ml and row["clip_done"] == 0
            want_faces = want_ml and row["faces_done"] == 0 and row["subtype"] != "screenshot"
            clip_fut = workers.submit(clip.embed_image, im) if want_clip else None
            found = []
            if want_faces:
                boxes, scores, kpss = faces.detect(im, 0.5)
                long_side = max(im.size)
                for box, score, kps in zip(boxes, scores, kpss):
                    if max(box[2] - box[0], box[3] - box[1]) < min_size * long_side:
                        continue
                    found.append((box, float(score), faces.embed(im, kps)))
            vec = clip_fut.result() if clip_fut else None

            w, h = im.size
            if vec is not None:
                con.execute("INSERT OR REPLACE INTO embeddings(asset_id, vec) VALUES(?,?)", (row["id"], vec.tobytes()))
            if want_faces:
                con.execute("DELETE FROM faces WHERE asset_id=? AND locked=0", (row["id"],))
                # i volti decisi a mano (aggiunti, spostati o tolti) restano: non li ricreo come doppioni
                kept = [tuple(r) for r in con.execute(
                    "SELECT x1, y1, x2, y2 FROM faces WHERE asset_id=? AND locked=1", (row["id"],))]
                found = [f for f in found if not any(
                    people.iou((f[0][0] / w, f[0][1] / h, f[0][2] / w, f[0][3] / h), k) > 0.5 for k in kept)]
                for box, score, fvec in found:
                    fid = con.execute(
                        "INSERT INTO faces(asset_id, x1, y1, x2, y2, score, vec) VALUES(?,?,?,?,?,?,?)",
                        (row["id"], float(box[0] / w), float(box[1] / h), float(box[2] / w), float(box[3] / h),
                         float(score), fvec.tobytes())).lastrowid
                    media.save_face_crop(im, tuple(box), fid)
                stats["faces"] += len(found)
            ml_skip = 2 if not row["stack_primary"] else None
            con.execute(
                "UPDATE assets SET thumb_done=1, hash=COALESCE(?, hash), error=NULL,"
                " clip_done=CASE WHEN ? THEN 1 WHEN ? IS NOT NULL THEN ? ELSE clip_done END,"
                " faces_done=CASE WHEN ? THEN 1 WHEN ? IS NOT NULL THEN ? WHEN ? THEN 2 ELSE faces_done END,"
                " width=COALESCE(width, ?), height=COALESCE(height, ?) WHERE id=?",
                (digest, want_clip, ml_skip, ml_skip, want_faces, ml_skip, ml_skip,
                 bool(want_ml and row["subtype"] == "screenshot"), w, h, row["id"]))
            stats["processed"] += 1
            con.commit()  # subito: così preferiti, album e nomi non restano in attesa del database
            if n % 5 == 0:
                j.progress(n, None, row["path"])
            if n % 400 == 0:
                search.invalidate()
    finally:
        con.commit()
        for _, fut in queue:
            fut.cancel()
        loaders.shutdown(wait=True, cancel_futures=True)
        workers.shutdown(wait=True)
        if clip:
            clip.release_visual()
        if faces:
            faces.release()
        search.invalidate()
    j.progress(stats["processed"] + stats["errors"])
    return stats


def start_index() -> bool:
    return job.start("index", run_index)
