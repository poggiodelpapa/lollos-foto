"""Server web locale (solo 127.0.0.1): API JSON + interfaccia statica."""
from __future__ import annotations

import json
import mimetypes
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import cache, config, db, geo, i18n, importer, jobs, maps, media, ml, ocr, people, scanner, search, share
from .i18n import t

app = FastAPI(title=config.APP_NAME, docs_url=None, redoc_url=None)
CACHE_LONG = {"Cache-Control": "private, max-age=604800"}


@app.on_event("shutdown")
def _shutdown() -> None:
    share.abort_on_exit()
    config.clear_session_cache()


@app.on_event("startup")
def _startup() -> None:
    config.ensure_dirs()
    db.init()
    ocr.ensure_table()
    maps.ensure_address_table()
    share.ensure_table()
    geo.relabel()   # la lingua del Mac può essere cambiata dall'ultima volta
    threading.Thread(target=_housekeeping, daemon=True).start()
    threading.Thread(target=_presence_check, daemon=True).start()


def _presence_check() -> None:
    """All'avvio: i file cancellati a mano dal disco dall'ultima volta spariscono subito dalla libreria."""
    try:
        if jobs.job.state["running"]:
            return
        n = scanner.check_presence()
        if n:
            print(t("{n} file non più presenti sul disco: tolti dalla libreria", n=n))
            search.invalidate()
    except Exception as e:  # noqa: BLE001
        print(t("controllo dei file non riuscito: {error}", error=e))


def _housekeeping() -> None:
    while True:
        time.sleep(120)
        try:
            if ml.available():
                ml.clip().release_text_if_idle()
        except Exception:
            pass
        try:
            # copia di sicurezza del database, solo se è cambiato dall'ultima e a lavori fermi
            if not jobs.job.state["running"] and config.DB_PATH.exists():
                db.backup_if_due()
        except Exception as e:  # noqa: BLE001
            print(t("backup del database non riuscito: {error}", error=e))


_LOCAL_HOSTS = ("127.0.0.1", "localhost", "[::1]")


@app.middleware("http")
async def _no_cache_static(request, call_next):
    # Solo questo Mac: rifiuto richieste arrivate con un altro nome host (DNS rebinding) e
    # modifiche inviate da pagine di altri siti aperte nel browser.
    host = (request.headers.get("host") or "").rsplit(":", 1)[0]
    if host not in _LOCAL_HOSTS:
        return JSONResponse({"detail": t("Host non consentito")}, status_code=403)
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin:
        if origin.split("://", 1)[-1].rsplit(":", 1)[0] not in _LOCAL_HOSTS:
            return JSONResponse({"detail": t("Origine non consentita")}, status_code=403)
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _asset(asset_id: int):
    row = db.connect().execute("SELECT * FROM assets WHERE id=?", (asset_id,)).fetchone()
    if not row:
        raise HTTPException(404, t("Elemento non trovato"))
    return row


def _original_path(row) -> Path:
    p = config.library_root() / row["path"]
    if not p.exists():
        raise HTTPException(503, t("Originale non disponibile: collega l'hard disk"))
    return p


# --------------------------------------------------------------------------- stato

@app.get("/api/status")
def status():
    con = db.connect()
    c = con.execute(
        f"SELECT COUNT(*) total, SUM(kind!='video') photos, SUM(kind='video') videos,"
        f" SUM(lat IS NOT NULL) geotagged, SUM(size) bytes FROM assets WHERE {db.VISIBLE} AND stack_primary=1").fetchone()
    online = config.library_online()
    root = config.library_root()
    disk = None
    if online:
        u = shutil.disk_usage(root)
        disk = {"free": u.free, "total": u.total}
    return {
        "app": config.APP_NAME, "online": online, "root": str(root), "disk": disk,
        "counts": {"total": c["total"] or 0, "photos": c["photos"] or 0, "videos": c["videos"] or 0,
                   "geotagged": c["geotagged"] or 0, "bytes": c["bytes"] or 0,
                   "people": con.execute("SELECT COUNT(*) c FROM people WHERE hidden=0").fetchone()["c"],
                   "pending": max(jobs.pending_media(), jobs.pending_vectors(), ocr.pending())
                   if not jobs.job.state["running"] else None},
        "models": ml.available(), "job": jobs.job.snapshot(), "last_index": db.kv_get("last_index"),
        "version": search._state["version"],
    }


@app.post("/api/index/start")
def index_start():
    if not config.library_online():
        raise HTTPException(503, t("Hard disk non collegato"))
    return {"started": jobs.start_index()}


@app.post("/api/address/{asset_id}")
def address(asset_id: int):
    """Indirizzo del punto in cui è stata scattata la foto: lo chiede a OpenStreetMap SOLO su richiesta esplicita."""
    r = _asset(asset_id)
    if r["lat"] is None:
        raise HTTPException(404, t("Questa foto non ha una posizione"))
    cached = maps.address_of(asset_id)
    if cached:
        return cached
    if not config.load().get("maps_online", True):
        raise HTTPException(409, t("La ricerca su OpenStreetMap è disattivata in Impostazioni"))
    try:
        return maps.lookup_address(asset_id, r["lat"], r["lon"])
    except RuntimeError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, t("OpenStreetMap non risponde: riprova tra poco")) from e


@app.post("/api/job/stop")
def job_stop():
    jobs.job.stop()
    return {"ok": True}


@app.get("/api/settings")
def settings_get():
    cfg = config.load()
    def size(d: Path) -> int:
        return sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) if d.exists() else 0
    return {"config": {"language": "auto", **cfg}, "data_dir": str(config.DATA_DIR),
            "sizes": {"thumbs": size(config.THUMB_DIR), "previews": size(config.PREVIEW_DIR) + size(config.MOTION_DIR),
                      "faces": size(config.FACE_DIR), "models": size(config.MODEL_DIR),
                      "db": config.DB_PATH.stat().st_size if config.DB_PATH.exists() else 0,
                      "previews_max": cache.previews.max_bytes},
            "backups": sorted(p.name for p in (config.DATA_DIR / "backups").glob("lollos-*.db"))}


@app.post("/api/settings")
def settings_set(body: dict = Body(...)):
    cfg = config.load()
    if "library_root" in body:
        p = Path(str(body["library_root"])).expanduser()
        if not p.is_dir():
            raise HTTPException(400, t("Cartella non trovata"))
        cfg["library_root"] = str(p)
    for k in ("face_similarity", "face_min_score"):
        if k in body:
            cfg[k] = float(body[k])
    if "face_min_cluster" in body:
        cfg["face_min_cluster"] = int(body["face_min_cluster"])
    purged = 0
    if "timeline_exclude" in body:
        cfg["timeline_exclude"] = [str(d).strip().strip("/") for d in body["timeline_exclude"] or []
                                   if str(d).strip().strip("/") and ".." not in str(d).split("/")]
    if "maps_online" in body:
        cfg["maps_online"] = bool(body["maps_online"])
    if "exclude_dirs" in body:
        if jobs.job.state["running"]:
            raise HTTPException(409, t("Attendi la fine del lavoro in corso"))
        seen, dirs = set(), []
        for d in body["exclude_dirs"] or []:
            d = str(d).strip().strip("/")
            if d and ".." not in d.split("/") and d.lower() not in seen:
                seen.add(d.lower())
                dirs.append(d)
        cfg["exclude_dirs"] = dirs
    if "language" in body:
        if jobs.job.state["running"]:   # l'indicizzazione sta scrivendo i nomi dei luoghi
            raise HTTPException(409, t("Attendi la fine del lavoro in corso"))
        cfg["language"] = body["language"] if body["language"] in i18n.LANGS else "auto"
    config.save(cfg)
    if "language" in body:
        from . import gazetteer
        i18n.reset()
        geo.relabel()
        gazetteer.invalidate()
        search.invalidate()
    if "exclude_dirs" in body:
        from . import gazetteer, scanner
        purged = scanner.purge_excluded()
        search.invalidate()
        if purged:
            gazetteer.build()
    return {"config": cfg, "purged": purged}


@app.post("/api/cache/clear-previews")
def clear_previews():
    """Svuota la cache delle anteprime grandi (sul Mac). Si rigenerano da sole quando servono."""
    for d in (config.PREVIEW_DIR, config.MOTION_DIR):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
    cache.previews.reset()
    cache.videos.reset()
    return {"ok": True}


# --------------------------------------------------------------------------- libreria

@app.get("/api/library")
def library(hidden: int = 0):
    """Tutta la libreria in forma compatta (a colonne): il browser filtra e impagina da solo."""
    con = db.connect()
    where = "hidden=1 AND missing=0" if hidden else f"{db.VISIBLE} AND stack_primary=1"
    rows = con.execute(
        "SELECT id, taken_ts, width, height, kind, duration, favorite, lat, lon, city, admin, country, cc, district,"
        f" folder, stack_count, subtype, is_motion, thumb_done FROM assets WHERE {where} AND meta_done=1"
        " ORDER BY taken_ts DESC, id DESC").fetchall()
    places, folders, subs = {}, {}, {}
    out = {k: [] for k in ("id", "t", "w", "h", "k", "d", "f", "lat", "lon", "p", "fo", "s", "sub", "m", "th")}
    kinds = {"image": 0, "video": 1, "raw": 2}
    for r in rows:
        out["id"].append(r["id"])
        out["t"].append(r["taken_ts"] or 0)
        out["w"].append(r["width"] or 4)
        out["h"].append(r["height"] or 3)
        out["k"].append(kinds[r["kind"]])
        out["d"].append(round(r["duration"]) if r["duration"] else 0)
        out["f"].append(r["favorite"])
        out["lat"].append(round(r["lat"], 5) if r["lat"] is not None else None)
        out["lon"].append(round(r["lon"], 5) if r["lon"] is not None else None)
        pk = (r["city"], r["admin"], r["country"], r["cc"], r["district"]) if r["city"] else None
        out["p"].append(places.setdefault(pk, len(places)) if pk else -1)
        out["fo"].append(folders.setdefault(r["folder"], len(folders)))
        out["s"].append(r["stack_count"])
        out["sub"].append(subs.setdefault(r["subtype"], len(subs)) if r["subtype"] else -1)
        out["m"].append(r["is_motion"])
        out["th"].append(1 if r["thumb_done"] == 1 else 0)
    out["places"] = [list(k) for k in places]
    out["folders"] = list(folders)
    outside = [d.strip().strip("/") for d in config.load().get("timeline_exclude", []) if d and d.strip()]
    out["folder_out"] = [1 if config.is_excluded(f, outside) else 0 for f in folders]   # fuori dalla home
    out["subtypes"] = list(subs)
    return JSONResponse(out)


@app.get("/api/asset/{asset_id}")
def asset_detail(asset_id: int):
    con = db.connect()
    r = _asset(asset_id)
    d = {k: r[k] for k in r.keys() if k not in ("hash", "stack_key", "meta_done", "geo_done", "thumb_done",
                                                "clip_done", "faces_done", "taken_ts")}
    d["available"] = (config.library_root() / r["path"]).exists()
    d["online"] = d["available"] or config.library_online()
    # disco collegato ma file assente: è stato cancellato o spostato a mano. Lo tolgo dalla libreria subito,
    # senza aspettare la prossima indicizzazione (sul disco non si tocca nulla).
    d["gone"] = not d["available"] and d["online"] and not r["missing"]
    if d["gone"] and not jobs.job.state["running"] and scanner.check_presence([asset_id]):
        search.invalidate()
    d["faces"] = [dict(f) for f in con.execute(
        "SELECT f.id, f.x1, f.y1, f.x2, f.y2, f.score, f.person_id, p.name FROM faces f"
        " LEFT JOIN people p ON p.id=f.person_id WHERE f.asset_id=? AND f.ignored=0 ORDER BY f.x1", (asset_id,))]
    d["stack"] = [dict(s) for s in con.execute(
        "SELECT id, name, ext, kind, size, width, height, stack_primary FROM assets WHERE stack_key=? AND hidden=0 AND missing=0"
        " ORDER BY stack_primary DESC, name", (r["stack_key"],))] if r["stack_count"] > 1 else []
    order = scanner.version_labels(d["stack"])
    for s, (_, label) in zip(d["stack"], order):
        s["label"] = label
    d["stack"] = [s for _, s in sorted(zip(order, d["stack"]), key=lambda x: x[0])]
    from . import tags
    d["tags"] = tags.of_asset(asset_id)
    d["text"] = ocr.text_of(asset_id)
    d["address"] = maps.address_of(asset_id)  # solo se chiesto in passato con "Mostra indirizzo"
    d["albums"] = [dict(a) for a in con.execute(
        "SELECT a.id, a.name FROM albums a JOIN album_assets x ON x.album_id=a.id WHERE x.asset_id=?", (asset_id,))]
    return d


@app.get("/api/thumb/{asset_id}")
def thumb(asset_id: int):
    p = config.shard(config.THUMB_DIR, asset_id, "webp")
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/webp", headers=CACHE_LONG)


@app.get("/api/face/{face_id}")
def face_thumb(face_id: int):
    p = config.shard(config.FACE_DIR, face_id, "webp")
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/webp", headers=CACHE_LONG)


@app.get("/api/preview/{asset_id}")
def preview(asset_id: int):
    cached = config.shard(config.PREVIEW_DIR, asset_id, "jpg")
    if not cached.exists():
        r = _asset(asset_id)
        try:
            media.ensure_preview(_original_path(r), r["kind"], asset_id, r["duration"])
        except HTTPException:
            # disco scollegato: ripiego sulla miniatura
            small = config.shard(config.THUMB_DIR, asset_id, "webp")
            if small.exists():
                return FileResponse(small, media_type="image/webp", headers={"X-Lollos-Fallback": "thumb"})
            raise
        except Exception as e:  # noqa: BLE001
            raise HTTPException(500, str(e)) from e
    else:
        cache.previews.touch(cached)
    return FileResponse(cached, media_type="image/jpeg", headers=CACHE_LONG)


@app.get("/api/original/{asset_id}")
def original(asset_id: int, download: int = 0):
    r = _asset(asset_id)
    p = _original_path(r)
    mt = mimetypes.guess_type(r["name"])[0] or "application/octet-stream"
    if r["ext"] == "mov":
        mt = "video/mp4"  # i browser riproducono i .mov H.264/HEVC se dichiarati così
    return FileResponse(p, media_type=mt, filename=r["name"] if download else None,
                        content_disposition_type="attachment" if download else "inline")


@app.get("/api/pano/{asset_id}")
def pano(asset_id: int):
    """Quanta parte della sfera copre la foto, dai dati GPano scritti nel file; null se non ci sono."""
    with open(_original_path(_asset(asset_id)), "rb") as f:
        head = f.read(512 * 1024)  # l'XMP sta all'inizio del file
    tags = dict(re.findall(rb'GPano:(\w+)(?:="|>)\s*([\d.]+)', head))
    names = {"full_w": b"FullPanoWidthPixels", "full_h": b"FullPanoHeightPixels", "crop_w": b"CroppedAreaImageWidthPixels",
             "crop_h": b"CroppedAreaImageHeightPixels", "left": b"CroppedAreaLeftPixels", "top": b"CroppedAreaTopPixels"}
    if any(v not in tags for v in names.values()):
        return None
    return {k: float(tags[v]) for k, v in names.items()}


_transcode_lock = threading.Lock()
_probe_cache: dict[int, bool] = {}
VIDEO_CACHE = config.VIDEO_DIR   # copie riadattate per il browser: tetto in cache.videos


def _tool_timeout(src: Path, mb_per_s: float) -> float:
    """Tempo massimo per ffmpeg su un video: largo (la velocità dipende dall'hard disk), ma mai infinito,
    così un file corrotto non tiene bloccati gli altri video dietro _transcode_lock."""
    try:
        size = src.stat().st_size
    except OSError:
        size = 0
    return 120 + size / (mb_per_s * 1024 ** 2)


def _browser_ready(asset_id: int, src: Path) -> bool:
    """Il browser riproduce il file così com'è? Serve: traccia video per prima, audio solo AAC, niente altro.

    Non lo sono, per esempio, i video Olympus (audio PCM: Firefox resta muto) e quelli del Pixel 7a
    (una traccia di dati prima di quella video: in Firefox l'audio a volte non parte).
    """
    if asset_id in _probe_cache:
        return _probe_cache[asset_id]
    probe = config.tool("ffprobe")
    if not probe:
        return True
    try:
        out = subprocess.run([probe, "-v", "error", "-show_entries", "stream=codec_type,codec_name", "-of", "json",
                              str(src)], capture_output=True, text=True, timeout=30).stdout
    except subprocess.TimeoutExpired:
        return True  # non riesco a capirlo: provo con l'originale (non lo metto in cache: ritento la prossima volta)
    streams = json.loads(out or "{}").get("streams", [])
    ok = (bool(streams) and streams[0].get("codec_type") == "video"
          and all(s.get("codec_name") == "aac" for s in streams if s.get("codec_type") == "audio")
          and sum(s.get("codec_type") == "audio" for s in streams) <= 1)
    _probe_cache[asset_id] = ok
    return ok


@app.get("/api/video/{asset_id}")
def video(asset_id: int):
    """Il video per il visualizzatore: l'originale se il browser lo regge, altrimenti una copia sul Mac
    con le stesse immagini (non ricodificate) e l'audio convertito in AAC."""
    out = VIDEO_CACHE / f"{asset_id}.mp4"
    if out.exists():  # copia già pronta: basta quella, anche a disco scollegato
        cache.videos.touch(out)
    else:
        src = _original_path(_asset(asset_id))
        if _browser_ready(asset_id, src):
            return original(asset_id)
        VIDEO_CACHE.mkdir(parents=True, exist_ok=True)
        ffmpeg = config.tool("ffmpeg")
        if not ffmpeg:
            return original(asset_id)
        with _transcode_lock:
            if not out.exists():
                tmp = VIDEO_CACHE / f"{asset_id}.tmp.mp4"
                try:
                    res = subprocess.run(
                        [ffmpeg, "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy",
                         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-map_metadata", "-1", str(tmp)],
                        capture_output=True, timeout=_tool_timeout(src, 10))
                except subprocess.TimeoutExpired:
                    res = None
                if res is None or res.returncode != 0:
                    tmp.unlink(missing_ok=True)
                    return original(asset_id)
                tmp.replace(out)
                cache.videos.added(out)
    return FileResponse(out, media_type="video/mp4")


@app.post("/api/reveal/{asset_id}")
def reveal(asset_id: int):
    """Mostra il file originale nel Finder (lo seleziona soltanto: nessuna modifica)."""
    r = _asset(asset_id)
    p = _original_path(r)
    subprocess.run(["/usr/bin/open", "-R", str(p)], check=False)
    return {"ok": True}


# --------------------------------------------------------------------------- condivisione (zip in Download)

@app.post("/api/share/summary")
def share_summary(body: dict = Body(...)):
    return share.summary([int(i) for i in body.get("ids", [])])


@app.post("/api/share/start")
def share_start(body: dict = Body(...)):
    try:
        return share.start([int(i) for i in body.get("ids", [])], str(body.get("name") or ""))
    except (RuntimeError, ValueError, OSError) as e:
        raise HTTPException(409, str(e)) from e


@app.get("/api/share/status")
def share_status():
    return share.status()


@app.post("/api/share/cancel")
def share_cancel():
    share.cancel()
    return {"ok": True}


@app.post("/api/share/send")
def share_send():
    try:
        return share.open_window()
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e


@app.post("/api/share/trash")
def share_trash():
    try:
        return share.trash_zip()
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e


@app.get("/api/shares")
def shares_list():
    return {"shares": share.list_shares(), "window": share.window_available()}


@app.delete("/api/shares/{share_id}")
def shares_forget(share_id: int):
    share.forget(share_id)
    return {"ok": True}


@app.post("/api/share/open")
def share_open(body: dict = Body(default={})):
    share.reveal_and_open_site() if body.get("site") else share.reveal()
    return {"ok": True}


@app.get("/api/playable/{asset_id}")
def playable(asset_id: int):
    """Versione MP4/H.264 per i video che il browser non sa riprodurre (creata una volta, sul Mac)."""
    r = _asset(asset_id)
    out = config.shard(config.MOTION_DIR, asset_id, "play.mp4")
    if not out.exists():
        src = _original_path(r)
        ffmpeg = config.tool("ffmpeg")
        if not ffmpeg:
            raise HTTPException(500, t("ffmpeg non trovato"))
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.mp4")
        with _transcode_lock:
            if not out.exists():
                try:
                    res = subprocess.run(
                        [ffmpeg, "-v", "error", "-y", "-i", str(src), "-c:v", "h264_videotoolbox", "-b:v", "8M",
                         "-vf", "scale='min(1920,iw)':-2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart",
                         str(tmp)], capture_output=True, timeout=_tool_timeout(src, 2))
                except subprocess.TimeoutExpired:
                    res = None
                if res is None or res.returncode != 0:
                    tmp.unlink(missing_ok=True)
                    raise HTTPException(500, t("Conversione video fallita"))
                tmp.replace(out)
                cache.videos.added(out)
    else:
        cache.videos.touch(out)
    return FileResponse(out, media_type="video/mp4")


@app.get("/api/motion/{asset_id}")
def motion(asset_id: int):
    r = _asset(asset_id)
    cached = config.shard(config.MOTION_DIR, asset_id, "mp4")
    if cached.exists():
        cache.previews.touch(cached)
    p = cached if cached.exists() else media.ensure_motion(_original_path(r), asset_id)
    if not p:
        raise HTTPException(404, t("Nessun video incorporato"))
    return FileResponse(p, media_type="video/mp4")


def _ids(body: dict) -> list[int]:
    ids = [int(i) for i in body.get("ids", [])]
    if not ids:
        raise HTTPException(400, t("Nessun elemento"))
    return ids


@app.post("/api/assets/favorite")
def set_favorite(body: dict = Body(...)):
    con = db.connect()
    con.executemany("UPDATE assets SET favorite=? WHERE id=?", [(1 if body.get("value") else 0, i) for i in _ids(body)])
    con.commit()
    return {"ok": True}


@app.post("/api/assets/hide")
def set_hidden(body: dict = Body(...)):
    """Nasconde dalla libreria (solo nel database: il file sul disco non viene toccato)."""
    con = db.connect()
    value = 1 if body.get("value") else 0
    for i in _ids(body):
        key = con.execute("SELECT stack_key FROM assets WHERE id=?", (i,)).fetchone()
        if key:
            con.execute("UPDATE assets SET hidden=? WHERE stack_key=?", (value, key["stack_key"]))
    con.commit()
    from . import scanner
    scanner.rebuild_stacks()
    search.invalidate()
    return {"ok": True}


# --------------------------------------------------------------------------- ricerca

def _norm(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


_warming = threading.Lock()


@app.post("/api/search/warm")
def search_warm():
    """L'utente ha cliccato nella barra di ricerca: mentre scrive preparo modello del testo e indice delle foto,
    così la ricerca risponde subito anche dopo una pausa. Non aspetta: risponde e lavora in sottofondo."""
    def warm():
        if not _warming.acquire(blocking=False):
            return  # c'è già un riscaldamento in corso
        try:
            if ml.available():
                ml.clip().warm_text()
            search.matrix()
        except Exception as e:  # noqa: BLE001
            print(t("preparazione della ricerca non riuscita: {error}", error=e))
        finally:
            _warming.release()
    threading.Thread(target=warm, daemon=True).start()
    return {"ok": True}


@app.get("/api/search")
def do_search(q: str, mode: str = ""):
    from . import query
    if not q.strip():
        return {"query": "", "understood": [], "text": "", "tabs": [], "default": None, "people": [], "places": []}
    return query.run(q, content_only=(mode == "content"))


@app.get("/api/tags")
def tags_list():
    from . import tags
    tags.ensure()
    return {"tags": tags.listing()}


@app.get("/api/tags/{key}")
def tag_detail(key: str):
    from . import tags, vocab
    if key not in vocab.BY_KEY:
        raise HTTPException(404, t("Categoria non trovata"))
    return {**vocab.describe(key), "ids": tags.ids_for(key)}


@app.get("/api/pois")
def pois_top():
    from . import gazetteer
    return {"pois": gazetteer.top(48)}


@app.get("/api/pois/{poi_id}")
def poi_detail(poi_id: int):
    from . import gazetteer
    p = gazetteer.get(poi_id)
    if not p:
        raise HTTPException(404, t("Luogo non trovato"))
    return {**{k: p[k] for k in ("id", "name", "kind_label", "lat", "lon", "radius")},
            "ids": gazetteer.assets_near(p["lat"], p["lon"], p["radius"])}


@app.get("/api/similar/{asset_id}")
def similar(asset_id: int):
    return {"ids": search.similar_to(asset_id)}


# --------------------------------------------------------------------------- persone

@app.get("/api/people")
def people_list(hidden: int = 0):
    con = db.connect()
    rows = con.execute(
        "SELECT p.id, p.name, p.cover_face_id, p.hidden, COUNT(DISTINCT f.asset_id) count FROM people p"
        " JOIN faces f ON f.person_id=p.id JOIN assets a ON a.id=f.asset_id"
        " WHERE a.hidden=0 AND a.missing=0" + ("" if hidden else " AND p.hidden=0") +
        " GROUP BY p.id ORDER BY (p.name IS NULL OR p.name=''), count DESC").fetchall()
    return {"people": [dict(r) for r in rows]}


@app.get("/api/people/{pid}")
def person_detail(pid: int):
    con = db.connect()
    p = con.execute("SELECT * FROM people WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404)
    faces = con.execute(
        "SELECT f.id, f.asset_id, f.score, f.locked FROM faces f JOIN assets a ON a.id=f.asset_id"
        " WHERE f.person_id=? AND a.hidden=0 AND a.missing=0 ORDER BY a.taken_ts DESC", (pid,)).fetchall()
    return {**dict(p), "ids": list(dict.fromkeys(f["asset_id"] for f in faces)),
            "faces": [{"id": f["id"], "asset_id": f["asset_id"], "score": round(f["score"], 3), "locked": f["locked"]}
                      for f in faces]}


@app.post("/api/people/merge")
def people_merge(body: dict = Body(...)):
    people.merge(int(body["target"]), [int(s) for s in body["sources"]])
    return {"ok": True}


@app.post("/api/people/recluster")
def people_recluster():
    people.reset_unnamed()
    return people.cluster()


@app.post("/api/people/{pid}")
def person_update(pid: int, body: dict = Body(...)):
    con = db.connect()
    if "name" in body:
        name = (body["name"] or "").strip() or None
        if name:
            twin = con.execute("SELECT id FROM people WHERE name=? COLLATE NOCASE AND id!=?", (name, pid)).fetchone()
            if twin:  # stesso nome di una persona esistente: sono la stessa
                people.merge(twin["id"], [pid])
                return {"ok": True, "merged_into": twin["id"]}
        con.execute("UPDATE people SET name=? WHERE id=?", (name, pid))
    if "hidden" in body:
        con.execute("UPDATE people SET hidden=? WHERE id=?", (1 if body["hidden"] else 0, pid))
    if "cover_face_id" in body:
        fid = int(body["cover_face_id"])
        if not con.execute("SELECT 1 FROM faces WHERE id=? AND person_id=?", (fid, pid)).fetchone():
            raise HTTPException(400, t("Questo volto non appartiene alla persona"))
        con.execute("UPDATE people SET cover_face_id=?, cover_manual=1 WHERE id=?", (fid, pid))
    con.commit()
    return {"ok": True}


@app.post("/api/asset/{asset_id}/faces")
def face_add(asset_id: int, body: dict = Body(...)):
    """Aggiunge a mano una persona a una foto: riquadro normalizzato (0..1) e persona esistente o nuova."""
    from PIL import Image
    r = _asset(asset_id)
    if r["kind"] == "video":
        raise HTTPException(400, t("Le persone si aggiungono solo alle foto"))
    try:
        x1, y1, x2, y2 = (min(1.0, max(0.0, float(body[k]))) for k in ("x1", "y1", "x2", "y2"))
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(400, t("Riquadro non valido")) from e
    x1, x2, y1, y2 = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
    if x2 - x1 < 0.005 or y2 - y1 < 0.005:
        raise HTTPException(400, t("Riquadro troppo piccolo"))
    # l'immagine su cui hai disegnato: l'anteprima grande (anche a disco scollegato, se già creata),
    # altrimenti la creo dall'originale; senza disco e senza anteprima ripiego sulla miniatura
    src = config.shard(config.PREVIEW_DIR, asset_id, "jpg")
    if not src.exists():
        try:
            media.ensure_preview(_original_path(r), r["kind"], asset_id, r["duration"])
        except HTTPException:
            src = config.shard(config.THUMB_DIR, asset_id, "webp")
    if not src.exists():
        raise HTTPException(503, t("Foto non disponibile: collega l'hard disk"))
    with Image.open(src) as im:
        im = im.convert("RGB")
    con = db.connect()
    name = (body.get("new_name") or "").strip()
    if name:  # un nome già usato è la stessa persona
        twin = con.execute("SELECT id FROM people WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        pid = twin["id"] if twin else con.execute("INSERT INTO people(name) VALUES(?)", (name,)).lastrowid
    else:
        pid = int(body.get("person_id") or 0)
        if not con.execute("SELECT 1 FROM people WHERE id=?", (pid,)).fetchone():
            raise HTTPException(400, t("Persona non trovata"))
    return {"ok": True, **people.add_manual(asset_id, im, (x1, y1, x2, y2), pid)}


@app.post("/api/faces/{face_id}")
def face_update(face_id: int, body: dict = Body(...)):
    """Correzione manuale: sposta il volto su un'altra persona, lo stacca (person_id: null)
    o lo toglie del tutto dalla foto (ignore: true)."""
    con = db.connect()
    if body.get("ignore"):
        con.execute("UPDATE faces SET person_id=NULL, locked=1, ignored=1 WHERE id=?", (face_id,))
        con.commit()
        people.refresh_covers()
        return {"ok": True}
    pid = body.get("person_id")
    if body.get("new_name"):
        pid = con.execute("INSERT INTO people(name) VALUES(?)", (body["new_name"].strip(),)).lastrowid
    con.execute("UPDATE faces SET person_id=?, locked=1 WHERE id=?", (pid, face_id))
    con.commit()
    people.refresh_covers()
    return {"ok": True, "person_id": pid}


# --------------------------------------------------------------------------- album

@app.get("/api/albums")
def albums_list():
    con = db.connect()
    rows = con.execute(
        "SELECT a.id, a.name, COUNT(s.id) count,"
        " (SELECT x2.asset_id FROM album_assets x2 JOIN assets s2 ON s2.id=x2.asset_id WHERE x2.album_id=a.id"
        "   AND s2.hidden=0 AND s2.missing=0 ORDER BY s2.taken_ts DESC LIMIT 1) cover"
        " FROM albums a LEFT JOIN album_assets x ON x.album_id=a.id"
        " LEFT JOIN assets s ON s.id=x.asset_id AND s.hidden=0 AND s.missing=0"
        " GROUP BY a.id ORDER BY a.created_at DESC").fetchall()
    return {"albums": [dict(r) for r in rows]}


@app.post("/api/albums")
def album_create(body: dict = Body(...)):
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, t("Serve un nome"))
    con = db.connect()
    aid = con.execute("INSERT INTO albums(name) VALUES(?)", (name,)).lastrowid
    con.executemany("INSERT OR IGNORE INTO album_assets(album_id, asset_id) VALUES(?,?)",
                    [(aid, int(i)) for i in body.get("ids", [])])
    con.commit()
    return {"id": aid}


@app.get("/api/albums/{aid}")
def album_detail(aid: int):
    con = db.connect()
    a = con.execute("SELECT * FROM albums WHERE id=?", (aid,)).fetchone()
    if not a:
        raise HTTPException(404)
    ids = [r["asset_id"] for r in con.execute("SELECT asset_id FROM album_assets WHERE album_id=?", (aid,))]
    return {**dict(a), "ids": ids}


@app.post("/api/albums/{aid}")
def album_update(aid: int, body: dict = Body(...)):
    con = db.connect()
    if body.get("name"):
        con.execute("UPDATE albums SET name=? WHERE id=?", (body["name"].strip(), aid))
    if body.get("add"):
        con.executemany("INSERT OR IGNORE INTO album_assets(album_id, asset_id) VALUES(?,?)",
                        [(aid, int(i)) for i in body["add"]])
    if body.get("remove"):
        con.executemany("DELETE FROM album_assets WHERE album_id=? AND asset_id=?", [(aid, int(i)) for i in body["remove"]])
    con.commit()
    return {"ok": True}


@app.delete("/api/albums/{aid}")
def album_delete(aid: int):
    con = db.connect()
    con.execute("DELETE FROM albums WHERE id=?", (aid,))  # elimina solo l'album, non le foto
    con.commit()
    return {"ok": True}


# --------------------------------------------------------------------------- duplicati

@app.get("/api/duplicates")
def duplicates():
    con = db.connect()

    def describe(ids):
        q = ",".join("?" * len(ids))
        rows = {r["id"]: dict(r) for r in con.execute(
            f"SELECT id, path, size, width, height, taken_at FROM assets WHERE id IN ({q})", ids)}
        return [rows[i] for i in ids if i in rows]

    exact = []
    for r in con.execute(
            f"SELECT hash, GROUP_CONCAT(id) ids FROM assets WHERE {db.VISIBLE} AND hash IS NOT NULL"
            " GROUP BY hash, size HAVING COUNT(*) > 1 ORDER BY MAX(taken_ts) DESC"):
        exact.append(describe([int(i) for i in r["ids"].split(",")]))
    exact_sets = [set(x["id"] for x in g) for g in exact]
    near = [describe(g) for g in search.near_duplicates() if not any(set(g) <= s for s in exact_sets)]
    return {"exact": exact, "near": near[:400],
            "wasted": sum(sum(x["size"] for x in g[1:]) for g in exact)}


# --------------------------------------------------------------------------- import

@app.get("/api/import/sources")
def import_sources():
    return {"excluded": config.excluded_dirs(), **_import_sources()}


def _import_sources():
    return {"adb": bool(config.tool("adb")), "devices": importer.devices(),
            "groups": {k: t(v["label"]) for k, v in importer.ANDROID_GROUPS.items()},
            "folders": importer.suggestions(), "online": config.library_online(), "root": str(config.library_root())}


@app.post("/api/import/choose-folder")
def import_choose_folder():
    """Apre il selettore di cartelle di macOS e restituisce il percorso scelto."""
    try:
        r = subprocess.run(
            ["osascript", "-e", f'POSIX path of (choose folder with prompt "{t("Scegli la cartella da cui importare")}")'],
            capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return {"path": None}
    return {"path": r.stdout.strip() or None}


@app.post("/api/import/plan")
def import_plan(body: dict = Body(...)):
    try:
        return importer.make_plan(body["source"], body.get("since") or None)
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e
    except subprocess.TimeoutExpired as e:
        raise HTTPException(504, t("Il telefono non risponde")) from e


@app.post("/api/import/run")
def import_run(body: dict = Body(...)):
    try:
        return {"started": importer.run_plan(body["plan_id"], body.get("months") or None)}
    except RuntimeError as e:
        raise HTTPException(400, str(e)) from e


# --------------------------------------------------------------------------- interfaccia

@app.get("/", include_in_schema=False)
@app.get("/index.html", include_in_schema=False)
def index():
    """La pagina, con la lingua dell'app scritta in <html lang>: da lì la legge l'interfaccia (web/js/i18n.js)."""
    page = (config.WEB_DIR / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(page.replace('<html lang="it">', f'<html lang="{i18n.lang()}">', 1))


app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True), name="web")
