"""Modelli locali (ONNX, girano offline sul Mac).

- Ricerca smart: SigLIP2 multilingue (capisce l'italiano), nelle versioni pubblicate da Immich.
  Il modello in uso è CLIP_MODEL; cambiandolo, i vettori delle foto vengono ricalcolati dalle miniature.
- Volti: SCRFD (rilevamento) + ArcFace (riconoscimento) del pacchetto buffalo_l.
"""
from __future__ import annotations

import hashlib
import json
import string
import threading
import time
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from . import config, i18n

HF = "https://huggingface.co/immich-app"
# Modelli di ricerca: scala e soglia sono quelle con cui ciascuno è stato addestrato (servono a
# trasformare una somiglianza in "quanto il modello è convinto").
CLIP_MODELS = {
    "ViT-B-16-SigLIP2__webli": {"scale": 112.669, "bias": -16.772},       # piccolo: 1,5 GB, veloce
    "ViT-L-16-SigLIP2-256__webli": {"scale": 108.050, "bias": -16.348},   # grande: 3,6 GB, più preciso
}
CLIP_MODEL = "ViT-B-16-SigLIP2__webli"
CLIP_DIR = f"clip/{CLIP_MODEL}"
CLIP_SCALE, CLIP_BIAS = CLIP_MODELS[CLIP_MODEL]["scale"], CLIP_MODELS[CLIP_MODEL]["bias"]
MODEL_FILES = {
    "faces/detection/model.onnx": f"{HF}/buffalo_l/resolve/main/detection/model.onnx",
    "faces/recognition/model.onnx": f"{HF}/buffalo_l/resolve/main/recognition/model.onnx",
}
_CLIP_READY = f"{CLIP_DIR}/.completo"   # scritto a scaricamento finito (i pesi sono in molti file)
GEO_FILES = {
    "cities500.zip": "https://download.geonames.org/export/dump/cities500.zip",
    "admin1CodesASCII.txt": "https://download.geonames.org/export/dump/admin1CodesASCII.txt",
    "countryInfo.txt": "https://download.geonames.org/export/dump/countryInfo.txt",
}


def missing_files() -> list[str]:
    miss = [k for k in MODEL_FILES if not (config.MODEL_DIR / k).exists()]
    if not (config.MODEL_DIR / _CLIP_READY).exists():
        miss.append(CLIP_DIR)
    if not (config.GEO_DIR / "cities.npz").exists():
        miss += [f"geo/{k}" for k in GEO_FILES if not (config.GEO_DIR / k).exists()]
    return miss


def _hf_listing(repo: str) -> dict[str, tuple[int | None, str | None]]:
    """Elenco pubblicato di un modello su Hugging Face: percorso -> (dimensione, sha256 se c'è)."""
    api = f"https://huggingface.co/api/models/immich-app/{repo}/tree/main?recursive=true"
    req = urllib.request.Request(api, headers={"User-Agent": "lollos-foto"})
    with urllib.request.urlopen(req, timeout=60) as r:
        listing = json.load(r)
    return {f["path"]: (f.get("size"), (f.get("lfs") or {}).get("oid"))
            for f in listing if f.get("type") == "file" and f.get("path")}


Download = tuple[Path, str, int | None, str | None]   # destinazione, indirizzo, dimensione, sha256 attesi


def _clip_files() -> list[Download]:
    """File del modello di ricerca, dall'elenco pubblicato (i pesi del testo sono divisi in molti file)."""
    out = []
    for path, (size, sha) in _hf_listing(CLIP_MODEL).items():
        if "rknpu" in path or path.endswith((".armnn", ".md", ".gitattributes")):
            continue
        if path == "config.json" or path.startswith(("visual/", "textual/")):
            out.append((config.MODEL_DIR / CLIP_DIR / path, f"{HF}/{CLIP_MODEL}/resolve/main/{path}", size, sha))
    return out


def _face_files() -> list[Download]:
    try:
        listing = _hf_listing("buffalo_l")
    except Exception:  # noqa: BLE001  (senza elenco controllo almeno la lunghezza dichiarata dal server)
        listing = {}
    out = []
    for rel, url in MODEL_FILES.items():
        size, sha = listing.get(rel.removeprefix("faces/"), (None, None))
        out.append((config.MODEL_DIR / rel, url, size, sha))
    return out


def _fetch(dest: Path, url: str, size: int | None, sha256: str | None) -> None:
    """Scarica in un file .part e lo rinomina solo se è completo e integro: dimensione dichiarata dal server,
    dimensione e impronta sha256 pubblicate (quando ci sono). Altrimenti lo cancella e lo segnala."""
    part = dest.with_suffix(dest.suffix + ".part")
    h = hashlib.sha256()
    got = 0
    req = urllib.request.Request(url, headers={"User-Agent": "lollos-foto"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
            declared = r.headers.get("Content-Length")
            while chunk := r.read(1 << 20):
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
        problem = None
        if declared and declared.isdigit() and got != int(declared):
            problem = i18n.t("ricevuti {got} byte su {size}", got=got, size=declared)
        elif size is not None and got != size:
            problem = i18n.t("dimensione {got} invece di {size}", got=got, size=size)
        elif sha256 and h.hexdigest() != sha256:
            problem = i18n.t("impronta sha256 diversa da quella pubblicata")
        if problem:
            raise RuntimeError(i18n.t("{name}: scaricamento incompleto o rovinato ({problem}). Riprova.", name=dest.name, problem=problem))
        part.replace(dest)
    finally:
        part.unlink(missing_ok=True)


def download_all(log=print) -> None:
    """Scarica modelli e dati geografici mancanti (qualche GB, una volta sola)."""
    todo: list[Download] = _face_files() if any(not (config.MODEL_DIR / k).exists() for k in MODEL_FILES) else []
    clip_missing = not (config.MODEL_DIR / _CLIP_READY).exists()
    if clip_missing:
        todo += _clip_files()
    if not (config.GEO_DIR / "cities.npz").exists():
        todo += [(config.GEO_DIR / k, u, None, None) for k, u in GEO_FILES.items()]
    for dest, url, size, sha in todo:
        if dest.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        log(i18n.t("Scarico {name} …", name=dest.name))
        _fetch(dest, url, size, sha)
    if clip_missing:
        (config.MODEL_DIR / _CLIP_READY).write_text(CLIP_MODEL)
        for old in (config.MODEL_DIR / "clip").iterdir():   # modelli di ricerca non più in uso
            if old.is_dir() and old.name != CLIP_MODEL:
                import shutil
                shutil.rmtree(old, ignore_errors=True)


# CoreML (GPU e Neural Engine del Mac) contro la sola CPU, misurato su un M2 con 8 GB e 100 foto della libreria,
# risultati identici (somiglianza dei vettori 1 - 1e-7, stesse foto più simili, stessi volti):
#   volti, rilevamento      97 -> 49 ms a foto, si prepara in 0,5 s
#   volti, riconoscimento   55 ->  9 ms a volto, si prepara in 1,2 s
#   ricerca, immagini      117 -> 29 ms a foto, ma si prepara in circa 3 minuti (37 s anche con la versione
#                          compilata salvata, che occupa 1,7 GB): conviene solo per molte foto insieme.
# CoreML compila il modello in una cartella temporanea che toglie da solo: sul Mac non resta nulla.
VISUAL_COREML_MIN = 3000   # foto da analizzare oltre le quali il modello di ricerca passa a CoreML


def _session(rel: str, coreml: bool = False):
    import onnxruntime as ort
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.log_severity_level = 3
    path = str(config.MODEL_DIR / rel)
    if coreml and "CoreMLExecutionProvider" in ort.get_available_providers():
        try:
            return ort.InferenceSession(path, sess_options=opts, providers=[
                ("CoreMLExecutionProvider", {"ModelFormat": "MLProgram", "MLComputeUnits": "ALL"}), "CPUExecutionProvider"])
        except Exception as e:  # noqa: BLE001  (CoreML non riesce: si lavora sulla CPU, solo più lentamente)
            print(i18n.t("CoreML non disponibile per {model}: {error}", model=rel, error=e))
    return ort.InferenceSession(path, sess_options=opts, providers=["CPUExecutionProvider"])


# --------------------------------------------------------------------------- ricerca smart

_PUNCT = str.maketrans("", "", string.punctuation)


class Clip:
    def __init__(self) -> None:
        self._visual = None
        self._textual = None
        self._tok = None
        self._lock = threading.Lock()
        self._text_used = 0.0
        self._visual_coreml = False
        cfg = json.loads((config.MODEL_DIR / CLIP_DIR / "config.json").read_text())
        self.size = cfg["vision_cfg"]["image_size"]
        self.ctx = cfg["text_cfg"]["context_length"]
        self.dim = cfg["embed_dim"]

    def prepare_visual(self, photos: int) -> None:
        """Prima di un lavoro: con tante foto da analizzare il modello delle immagini va su CoreML (vedi sopra)."""
        want = photos >= VISUAL_COREML_MIN
        with self._lock:
            if want != self._visual_coreml:
                self._visual = None
            self._visual_coreml = want

    def embed_image(self, im: Image.Image) -> np.ndarray:
        with self._lock:
            if self._visual is None:
                self._visual = _session(f"{CLIP_DIR}/visual/model.onnx", coreml=self._visual_coreml)
        x = np.asarray(im.resize((self.size, self.size), Image.BICUBIC), dtype=np.float32) / 255.0
        x = ((x - 0.5) / 0.5).transpose(2, 0, 1)[None]
        v = self._visual.run(None, {"image": x})[0][0]
        return (v / np.linalg.norm(v)).astype(np.float32)

    def embed_text(self, text: str) -> np.ndarray:
        return self._embed_text(" ".join(text.lower().translate(_PUNCT).split()))

    def _ensure_text(self) -> None:
        """Carica tokenizer e modello del testo se non ci sono (circa 3 secondi). Va chiamata con _lock preso."""
        if self._textual is None:
            from tokenizers import Tokenizer
            self._tok = Tokenizer.from_file(str(config.MODEL_DIR / CLIP_DIR / "textual/tokenizer.json"))
            self._tok.enable_padding(length=self.ctx, pad_id=0, pad_token="<pad>")
            self._tok.enable_truncation(max_length=self.ctx)
            self._textual = _session(f"{CLIP_DIR}/textual/model.onnx")
            self._text_input = self._textual.get_inputs()[0]
        self._text_used = time.time()

    def warm_text(self) -> None:
        """Prepara il modello del testo prima che serva (quando l'utente inizia a scrivere una ricerca)."""
        with self._lock:
            self._ensure_text()

    @lru_cache(maxsize=256)
    def _embed_text(self, text: str) -> np.ndarray:
        with self._lock:
            self._ensure_text()
            dtype = np.int64 if "int64" in self._text_input.type else np.int32
            ids = np.array([self._tok.encode(text).ids], dtype=dtype)
            v = self._textual.run(None, {self._text_input.name: ids})[0][0]
        return (v / np.linalg.norm(v)).astype(np.float32)

    def release_text_if_idle(self, seconds: float = 900) -> None:
        """Il modello di testo occupa 1-2 GB di RAM: lo scarico se non cerchi da un po'."""
        with self._lock:
            if self._textual is not None and time.time() - self._text_used > seconds:
                self._textual = None

    def release_visual(self) -> None:
        with self._lock:
            self._visual = None


# --------------------------------------------------------------------------- volti

_ARCFACE_DST = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366],
                         [41.5493, 92.3655], [70.7299, 92.2041]], dtype=np.float64)


def _umeyama(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """Trasformazione di similarità (scala, rotazione, traslazione) src -> dst, matrice 2x3."""
    src, dst = src.astype(np.float64), dst.astype(np.float64)
    mu_s, mu_d = src.mean(0), dst.mean(0)
    s, d = src - mu_s, dst - mu_d
    cov = d.T @ s / len(src)
    U, S, Vt = np.linalg.svd(cov)
    sign = np.ones(2)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0:
        sign[1] = -1
    R = U @ np.diag(sign) @ Vt
    scale = (S * sign).sum() / s.var(0).sum()
    M = np.zeros((2, 3))
    M[:, :2] = scale * R
    M[:, 2] = mu_d - scale * R @ mu_s
    return M


def _nms(boxes: np.ndarray, scores: np.ndarray, thr: float = 0.4) -> list[int]:
    x1, y1, x2, y2 = boxes.T
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    order = scores.argsort()[::-1]
    keep = []
    while order.size:
        i = order[0]
        keep.append(int(i))
        xx1, yy1 = np.maximum(x1[i], x1[order[1:]]), np.maximum(y1[i], y1[order[1:]])
        xx2, yy2 = np.minimum(x2[i], x2[order[1:]]), np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0, xx2 - xx1 + 1) * np.maximum(0, yy2 - yy1 + 1)
        iou = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[1:][iou <= thr]
    return keep


class Faces:
    DET = 640

    def __init__(self) -> None:
        self._det = None
        self._rec = None

    def _load(self) -> None:
        if self._det is None:
            self._det = _session("faces/detection/model.onnx", coreml=True)
            self._rec = _session("faces/recognition/model.onnx", coreml=True)
            self._det_in = self._det.get_inputs()[0].name
            self._rec_in = self._rec.get_inputs()[0].name

    def detect(self, im: Image.Image, min_score: float = 0.5) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Riquadri (n,4), punteggi (n,), punti chiave (n,5,2) in pixel dell'immagine passata."""
        self._load()
        w, h = im.size
        scale = self.DET / max(w, h)
        rw, rh = max(1, round(w * scale)), max(1, round(h * scale))
        canvas = np.zeros((self.DET, self.DET, 3), dtype=np.float32)
        canvas[:rh, :rw] = np.asarray(im.resize((rw, rh), Image.BILINEAR), dtype=np.float32)
        blob = ((canvas - 127.5) / 128.0).transpose(2, 0, 1)[None]
        outs = self._det.run(None, {self._det_in: blob})
        boxes, scores, kpss = [], [], []
        for i, stride in enumerate((8, 16, 32)):
            sc = outs[i].reshape(-1)
            bb = outs[i + 3].reshape(-1, 4) * stride
            kp = outs[i + 6].reshape(-1, 10) * stride
            n = self.DET // stride
            ys, xs = np.mgrid[:n, :n]
            centers = np.stack([xs, ys], axis=-1).astype(np.float32).reshape(-1, 2) * stride
            centers = np.repeat(centers, 2, axis=0)  # 2 ancore per cella
            pos = np.where(sc >= min_score)[0]
            if not len(pos):
                continue
            c, b, k = centers[pos], bb[pos], kp[pos]
            boxes.append(np.stack([c[:, 0] - b[:, 0], c[:, 1] - b[:, 1], c[:, 0] + b[:, 2], c[:, 1] + b[:, 3]], axis=1))
            scores.append(sc[pos])
            kpss.append((k.reshape(-1, 5, 2) + c[:, None, :]))
        if not boxes:
            return np.zeros((0, 4)), np.zeros((0,)), np.zeros((0, 5, 2))
        boxes, scores, kpss = np.concatenate(boxes) / scale, np.concatenate(scores), np.concatenate(kpss) / scale
        keep = _nms(boxes, scores)
        return boxes[keep], scores[keep], kpss[keep]

    def embed(self, im: Image.Image, kps: np.ndarray) -> np.ndarray:
        """Vettore identità (512) del volto, allineato sui 5 punti chiave."""
        self._load()
        M = _umeyama(kps, _ARCFACE_DST)
        A = np.vstack([M, [0, 0, 1]])
        inv = np.linalg.inv(A)  # PIL vuole la mappa uscita -> ingresso
        crop = im.transform((112, 112), Image.AFFINE, data=inv[:2].reshape(-1).tolist(), resample=Image.BILINEAR)
        x = ((np.asarray(crop, dtype=np.float32) - 127.5) / 127.5).transpose(2, 0, 1)[None]
        v = self._rec.run(None, {self._rec_in: x})[0][0]
        return (v / np.linalg.norm(v)).astype(np.float32)

    def release(self) -> None:
        self._det = self._rec = None


_clip: Clip | None = None
_faces: Faces | None = None
_singleton_lock = threading.Lock()


def clip() -> Clip:
    global _clip
    with _singleton_lock:
        if _clip is None:
            _clip = Clip()
        return _clip


def faces() -> Faces:
    global _faces
    with _singleton_lock:
        if _faces is None:
            _faces = Faces()
        return _faces


def available() -> bool:
    return (config.MODEL_DIR / _CLIP_READY).exists() and all((config.MODEL_DIR / k).exists() for k in MODEL_FILES)


def confidence(sim: float) -> float:
    """Quanto il modello è convinto che testo e foto corrispondano (0..1), data la somiglianza."""
    return 1.0 / (1.0 + float(np.exp(-(CLIP_SCALE * sim + CLIP_BIAS))))
