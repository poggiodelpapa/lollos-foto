"""Decodifica, miniature, anteprime e video delle Motion Photo. Legge gli originali, scrive solo in DATA_DIR."""
from __future__ import annotations

import hashlib
import io
import subprocess
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from . import cache, config, i18n

Image.MAX_IMAGE_PIXELS = 400_000_000  # panorami grandi
BASE_SIDE = 1600   # lato lungo dell'immagine di lavoro (miniatura, volti, ricerca)
THUMB_SHORT = 360
THUMB_LONG_MAX = 1400
PREVIEW_SIDE = 2560
# tempi massimi per i programmi esterni: un file corrotto può bloccarli, e senza limite si fermerebbe tutto
TOOL_TIMEOUT = 60      # un fotogramma, un'anteprima da un RAW


def _tmp(ext: str) -> Path:
    config.TMP_DIR.mkdir(parents=True, exist_ok=True)
    return config.TMP_DIR / f"{uuid.uuid4().hex}.{ext}"


def file_hash(path: Path, data: bytes | None = None) -> str:
    """Impronta del contenuto. Per i file grandi (video): dimensione + primi e ultimi 2 MB."""
    h = hashlib.blake2b(digest_size=16)
    if data is not None:
        h.update(data)
        return h.hexdigest()
    size = path.stat().st_size
    with open(path, "rb") as f:
        if size <= 16 * 1024 * 1024:
            h.update(f.read())
        else:
            h.update(str(size).encode())
            h.update(f.read(2 * 1024 * 1024))
            f.seek(-2 * 1024 * 1024, 2)
            h.update(f.read())
    return h.hexdigest()


def _open_pil(src, max_side: int) -> Image.Image:
    im = Image.open(src)
    if im.format == "JPEG":
        im.draft("RGB", (max_side, max_side))  # decodifica già ridotta: molto più veloce
    im = ImageOps.exif_transpose(im)
    if im.mode != "RGB":
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
    if max(im.size) > max_side:
        im.thumbnail((max_side, max_side), Image.LANCZOS)
    return im


_ORIENT = {3: Image.ROTATE_180, 6: Image.ROTATE_270, 8: Image.ROTATE_90,
           2: Image.FLIP_LEFT_RIGHT, 4: Image.FLIP_TOP_BOTTOM, 5: Image.TRANSPOSE, 7: Image.TRANSVERSE}


def _raw_to_jpeg(path: Path, max_side: int) -> Path:
    """JPEG da un RAW: prima l'anteprima incorporata (veloce), altrimenti sviluppo con sips (macOS)."""
    out = _tmp("jpg")
    exe = config.tool("exiftool")
    if exe:
        for tag in ("-JpgFromRaw", "-PreviewImage"):
            try:
                r = subprocess.run([exe, "-b", tag, str(path)], capture_output=True, timeout=TOOL_TIMEOUT)
            except subprocess.TimeoutExpired:
                break  # exiftool bloccato su questo file: provo con sips
            if r.returncode != 0 or len(r.stdout) < 50_000:
                continue
            try:
                im = Image.open(io.BytesIO(r.stdout))
                if max(im.size) < min(max_side, 1200):
                    continue  # anteprima troppo piccola
                if im.getexif().get(0x0112, 1) == 1:
                    # l'anteprima non porta l'orientamento: uso quello del RAW
                    o = subprocess.run([exe, "-n", "-s3", "-Orientation", str(path)], capture_output=True, text=True,
                                       timeout=TOOL_TIMEOUT)
                    op = _ORIENT.get(int(o.stdout.strip() or 1))
                    if op is not None:
                        im.convert("RGB").transpose(op).save(out, "JPEG", quality=90)
                        return out
                out.write_bytes(r.stdout)
                return out
            except Exception:
                continue
    sips = config.tool("sips")
    if sips:
        try:
            r = subprocess.run([sips, "-s", "format", "jpeg", "-s", "formatOptions", "88", "-Z", str(max_side),
                                str(path), "--out", str(out)], capture_output=True, timeout=TOOL_TIMEOUT * 2)
        except subprocess.TimeoutExpired:
            out.unlink(missing_ok=True)
            raise RuntimeError(i18n.t("sips non riesce a sviluppare il RAW")) from None
        if r.returncode == 0 and out.exists() and out.stat().st_size > 0:
            return out
    raise RuntimeError(i18n.t("impossibile leggere il RAW"))


def _video_frame(path: Path, max_side: int, duration: float | None) -> Path:
    ffmpeg = config.tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(i18n.t("ffmpeg non trovato (brew install ffmpeg)"))
    out = _tmp("jpg")
    t = 0.0 if not duration else min(1.0, duration / 3)
    err = ""
    for seek in (t, 0.0):
        try:
            r = subprocess.run(
                [ffmpeg, "-v", "error", "-y", "-ss", f"{seek:.2f}", "-i", str(path), "-frames:v", "1",
                 "-vf", f"scale='min({max_side},iw)':'min({max_side},ih)':force_original_aspect_ratio=decrease",
                 "-q:v", "3", str(out)], capture_output=True, timeout=TOOL_TIMEOUT)
        except subprocess.TimeoutExpired:
            err = i18n.t("ffmpeg non ha risposto in {n} s", n=TOOL_TIMEOUT)
            continue
        if r.returncode == 0 and out.exists() and out.stat().st_size > 0:
            return out
        err = r.stderr.decode("utf-8", "replace")[-200:]
    out.unlink(missing_ok=True)
    raise RuntimeError(i18n.t("impossibile estrarre un fotogramma: {error}", error=err))


def load_base(path: Path, kind: str, duration: float | None = None, max_side: int = BASE_SIDE,
              want_hash: bool = True) -> tuple[Image.Image, str | None]:
    """Immagine RGB orientata con lato lungo <= max_side, più impronta del file."""
    if kind == "image":
        data = path.read_bytes()
        digest = file_hash(path, data) if want_hash else None
        return _open_pil(io.BytesIO(data), max_side), digest
    digest = file_hash(path) if want_hash else None
    tmp = _raw_to_jpeg(path, max_side) if kind == "raw" else _video_frame(path, max_side, duration)
    try:
        im = _open_pil(tmp, max_side)
        im.load()
    finally:
        tmp.unlink(missing_ok=True)
    return im, digest


def save_thumb(base: Image.Image, asset_id: int) -> None:
    w, h = base.size
    scale = min(1.0, THUMB_SHORT / min(w, h))
    if max(w, h) * scale > THUMB_LONG_MAX:
        scale = THUMB_LONG_MAX / max(w, h)
    im = base if scale >= 1 else base.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    out = config.shard(config.THUMB_DIR, asset_id, "webp")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    im.save(tmp, "WEBP", quality=78, method=4)
    tmp.replace(out)


def ensure_preview(path: Path, kind: str, asset_id: int, duration: float | None = None) -> Path:
    """Anteprima grande per il visualizzatore, generata alla prima apertura e poi tenuta in cache."""
    out = config.shard(config.PREVIEW_DIR, asset_id, "jpg")
    if out.exists():
        return out
    im, _ = load_base(path, kind, duration, max_side=PREVIEW_SIDE, want_hash=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    im.save(tmp, "JPEG", quality=86, optimize=False)
    tmp.replace(out)
    cache.previews.added(out)
    return out


def ensure_motion(path: Path, asset_id: int) -> Path | None:
    """Estrae il video incorporato in una Motion Photo (l'MP4 è accodato al JPEG)."""
    out = config.shard(config.MOTION_DIR, asset_id, "mp4")
    if out.exists():
        return out
    data = path.read_bytes()
    idx = data.rfind(b"ftyp")
    if idx < 1024:
        return None
    start = idx - 4
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(data[start:])
    tmp.replace(out)
    cache.previews.added(out)
    return out


def save_face_crop(base: Image.Image, box: tuple[float, float, float, float], face_id: int) -> None:
    """Ritaglio quadrato del volto per le copertine delle persone."""
    w, h = base.size
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    side = max(x2 - x1, y2 - y1) * 1.7
    l, t = int(max(0, cx - side / 2)), int(max(0, cy - side / 2))
    r, b = int(min(w, cx + side / 2)), int(min(h, cy + side / 2))
    crop = base.crop((l, t, r, b)).resize((160, 160), Image.LANCZOS)
    out = config.shard(config.FACE_DIR, face_id, "webp")
    out.parent.mkdir(parents=True, exist_ok=True)
    crop.save(out, "WEBP", quality=80)
