"""Testo scritto nelle foto (cartelli, targhe, menu, biglietti, schermate).

Usa il riconoscimento del testo di macOS (Vision): gira sul Mac, senza internet, ed è
veloce sui chip Apple. Il testo trovato finisce in un indice di ricerca nel database.

Per essere più precisi:
- a Vision si passano come "parole note" i nomi di luogo della libreria (città, quartieri,
  monumenti), così "Rivoli" non diventa "Rivoll";
- oltre alla lettura migliore si indicizzano anche le alternative che Vision considera
  plausibili per ogni riga (servono alla ricerca, non vengono mostrate);
- se una parola non compare da nessuna parte, la ricerca prova le parole scritte quasi uguali
  (una lettera di differenza), segnalandolo.
"""
from __future__ import annotations

import io
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from . import config, db, i18n, media

OCR_SIDE = 2400      # lato lungo dell'immagine per la prima lettura (veloce)
FULL_SIDE = 4096     # lato lungo per la seconda lettura a tasselli, solo se nella foto c'è del testo
MIN_CONF = 0.3
ALT_CANDIDATES = 3
LANGS = ["it-IT", "en-US", "de-DE", "fr-FR", "es-ES"]
VERSION = 2


def available() -> bool:
    try:
        import Vision  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def custom_words() -> list[str]:
    """Nomi propri della libreria che Vision deve riconoscere come parole vere."""
    con = db.connect()
    words: set[str] = set()
    for col in ("city", "district", "admin", "country"):
        for r in con.execute(f"SELECT DISTINCT {col} v FROM assets WHERE {col} IS NOT NULL AND {col} != ''"):
            words.add(r["v"])
    try:
        for r in con.execute("SELECT name FROM pois"):
            words.add(r["name"])
    except Exception:  # noqa: BLE001
        pass
    for r in con.execute("SELECT name FROM people WHERE name IS NOT NULL AND name != ''"):
        words.add(r["name"])
    out = set()
    for w in words:  # anche le singole parole dei nomi composti ("Castel", "Sant'Angelo")
        if re.fullmatch(r"[\w'’ .-]+", w):
            out.add(w)
        out.update(t for t in re.findall(r"[^\W\d_][\w'’]*", w) if len(t) >= 4)
    return sorted(out)[:3000]


_last_stats = threading.local()


def recognize(im: Image.Image, words: list[str] | None = None) -> tuple[str, str]:
    """(testo letto, riga per riga dall'alto in basso; parole delle letture alternative).

    In _last_stats restano l'altezza della riga più bassa (pixel) e la fiducia più bassa: servono
    a decidere se vale la pena una seconda lettura a tasselli."""
    import objc
    import Vision
    from Foundation import NSData

    if max(im.size) > OCR_SIDE:
        im = im.copy()
        im.thumbnail((OCR_SIDE, OCR_SIDE), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    raw = buf.getvalue()
    with objc.autorelease_pool():
        data = NSData.dataWithBytes_length_(raw, len(raw))
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, None)
        req = Vision.VNRecognizeTextRequest.alloc().init()
        req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
        req.setUsesLanguageCorrection_(True)
        req.setRecognitionLanguages_(LANGS)
        if words:
            req.setCustomWords_(words)
        ok, err = handler.performRequests_error_([req], None)
        if not ok:
            raise RuntimeError(i18n.t("riconoscimento del testo non riuscito: {error}", error=err))
        lines, alts = [], set()
        min_h, min_conf = 1e9, 1.0
        for obs in req.results() or []:
            cands = obs.topCandidates_(ALT_CANDIDATES)
            if not cands or cands[0].confidence() < MIN_CONF:
                continue
            min_h = min(min_h, obs.boundingBox().size.height * im.size[1])
            min_conf = min(min_conf, float(cands[0].confidence()))
            s = " ".join(str(cands[0].string()).split())
            if len(re.sub(r"[\W_]+", "", s)) < 2:
                continue
            box = obs.boundingBox()
            lines.append((-(box.origin.y + box.size.height), box.origin.x, s))
            main = set(_norm(s).split())
            for c in cands[1:]:
                alts.update(w for w in _norm(str(c.string())).split() if w not in main and len(w) >= 3)
    _last_stats.min_h, _last_stats.min_conf = min_h, min_conf
    return "\n".join(s for _, _, s in sorted(lines)), " ".join(sorted(alts))


def read_photo(im: Image.Image, words: list[str] | None = None) -> tuple[str, str]:
    """Prima una lettura dell'intera foto; se c'è del testo, una seconda su 4 tasselli sovrapposti
    a risoluzione piena, che recupera le scritte piccole e corregge quelle lette male."""
    small = im.copy()
    small.thumbnail((OCR_SIDE, OCR_SIDE), Image.LANCZOS)
    text, alt = recognize(small, words)
    if not text:
        return "", ""
    # Seconda lettura sempre, quando c'è del testo: Vision sbaglia anche righe che dà per sicure
    # ("Rivoll" con fiducia 1.0), e i tasselli a piena risoluzione le correggono.
    W, H = im.size
    lines = text.split("\n")
    seen = {_norm(l) for l in lines}
    alts = set(alt.split())
    for x in (0, int(W * .4)):
        for y in (0, int(H * .4)):
            t, a = recognize(im.crop((x, y, min(W, x + int(W * .6)), min(H, y + int(H * .6)))), words)
            alts.update(a.split())
            for l in t.split("\n"):
                n = _norm(l)
                if n and not any(n in s2 for s2 in seen):  # riga nuova (non già letta, nemmeno in parte)
                    seen.add(n)
                    lines.append(l)
    words_main = set(_norm(" ".join(lines)).split())
    # le letture dell'intera foto e dei tasselli si completano: tutto ciò che differisce va nelle alternative
    return "\n".join(lines), " ".join(sorted(w for w in alts if w not in words_main))


# --------------------------------------------------------------------------- indice

def ensure_table() -> None:
    """Tabella di ricerca (testo + alternative). Migra quella della prima versione, se c'è."""
    con = db.connect()
    con.execute('CREATE VIRTUAL TABLE IF NOT EXISTS ocr_text USING fts5(text, alt, tokenize="unicode61 remove_diacritics 2")')
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='ocr'").fetchone():
        con.execute("INSERT OR REPLACE INTO ocr_text(rowid, text, alt) SELECT rowid, text, '' FROM ocr")
        con.execute("DROP TABLE ocr")
    con.commit()


# da (ri)leggere: mai lette, oppure lette con la prima versione e con del testo trovato
_PENDING = (f"{db.VISIBLE} AND stack_primary=1 AND kind!='video' AND meta_done=1 AND thumb_done=1"
            f" AND (ocr_done=0 OR (ocr_done=1 AND id IN (SELECT rowid FROM ocr_text)))")


def pending() -> int:
    ensure_table()
    return db.connect().execute(f"SELECT COUNT(*) c FROM assets WHERE {_PENDING}").fetchone()["c"]


def process(j) -> dict:
    """Legge il testo nelle foto non ancora esaminate. Serve il disco: gli originali vengono solo letti."""
    stats = {"read": 0, "with_text": 0, "errors": 0}
    if not available() or not config.library_online():
        return stats
    ensure_table()
    con = db.connect()
    root = config.library_root()
    rows = con.execute(f"SELECT id, path, kind FROM assets WHERE {_PENDING} ORDER BY taken_ts DESC").fetchall()
    j.phase("ocr", i18n.t("Leggo il testo scritto nelle foto…"), len(rows))
    if not rows:
        return stats
    words = custom_words()

    def work(row) -> tuple[str, str]:
        if row["kind"] == "image":
            im = media._open_pil(root / row["path"], FULL_SIDE)
        else:
            im, _ = media.load_base(root / row["path"], row["kind"], None, max_side=FULL_SIDE, want_hash=False)
        return read_photo(im, words)

    pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="ocr")
    queue: list = []
    it = iter(rows)
    try:
        n = 0
        while not j.stopped():
            while len(queue) < 6 and (row := next(it, None)) is not None:
                queue.append((row, pool.submit(work, row)))
            if not queue:
                break
            row, fut = queue.pop(0)
            n += 1
            try:
                text, alt = fut.result()
                con.execute("DELETE FROM ocr_text WHERE rowid=?", (row["id"],))
                if text:
                    con.execute("INSERT INTO ocr_text(rowid, text, alt) VALUES(?,?,?)", (row["id"], text, alt))
                    stats["with_text"] += 1
                con.execute("UPDATE assets SET ocr_done=? WHERE id=?", (VERSION, row["id"]))
                stats["read"] += 1
            except Exception as e:  # noqa: BLE001
                if not config.library_online():
                    raise RuntimeError(i18n.t("Il disco è stato scollegato durante la lettura del testo")) from e
                j.error(row["path"], e)
                stats["errors"] += 1
                con.execute("UPDATE assets SET ocr_done=-1 WHERE id=?", (row["id"],))
            con.commit()
            if n % 5 == 0:
                j.progress(n, None, row["path"])
    finally:
        con.commit()
        for _, fut in queue:
            fut.cancel()
        pool.shutdown(wait=True, cancel_futures=True)
    j.progress(stats["read"] + stats["errors"])
    return stats


# --------------------------------------------------------------------------- ricerca

def _match(tokens: list[str]) -> str:
    return " ".join(f'"{t}"*' if len(t) >= 5 else f'"{t}"' for t in tokens)


def _query(match: str, allowed: set[int] | None, limit: int) -> list[int]:
    try:
        ids = [r["rowid"] for r in db.connect().execute(
            "SELECT o.rowid FROM ocr_text o JOIN assets a ON a.id=o.rowid WHERE ocr_text MATCH ? AND a.hidden=0"
            " AND a.missing=0 AND a.stack_primary=1 ORDER BY a.taken_ts DESC LIMIT ?", (match, limit))]
    except Exception:  # noqa: BLE001  (tabella non ancora creata o query non valida)
        return []
    return [i for i in ids if allowed is None or i in allowed]


def _close_terms(word: str, limit: int = 6) -> list[str]:
    """Parole lette nelle foto che differiscono di una sola lettera (per parole di almeno 6 lettere)."""
    con = db.connect()
    try:
        con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp.ocr_vocab USING fts5vocab(main, ocr_text, 'row')")
        terms = [r[0] for r in con.execute(
            "SELECT term FROM temp.ocr_vocab WHERE length(term) BETWEEN ? AND ? AND substr(term, 1, 2) = ?",
            (len(word) - 1, len(word) + 1, word[:2]))]
    except Exception:  # noqa: BLE001
        return []

    def one_edit(a: str, b: str) -> bool:
        if a == b or abs(len(a) - len(b)) > 1:
            return False
        if len(a) == len(b):
            return sum(x != y for x, y in zip(a, b)) == 1
        if len(a) > len(b):
            a, b = b, a
        return any(b[:i] + b[i + 1:] == a for i in range(len(b)))
    return [t for t in terms if one_edit(word, t)][:limit]


def find(tokens: list[str], allowed: set[int] | None = None, limit: int = 2000) -> tuple[list[int], list[str]]:
    """Foto in cui compaiono scritte tutte le parole date, e le parole "quasi uguali" usate al loro posto."""
    tokens = [t for t in " ".join(_norm(t) for t in tokens).split() if t]
    if not tokens:
        return [], []
    ids = _query(_match(tokens), allowed, limit)
    if ids:
        return ids, []
    # nessuna corrispondenza esatta: provo le letture con una lettera diversa ("Rivoll" per "Rivoli")
    used: list[str] = []
    parts = []
    for t in tokens:
        close = _close_terms(t) if len(t) >= 6 else []
        if close:
            used += close
            parts.append("(" + " OR ".join(f'"{c}"' for c in [t, *close]) + ")")
        else:
            parts.append(_match([t]))
    if not used:
        return [], []
    return _query(" AND ".join(parts), allowed, limit), used


def text_of(asset_id: int) -> str:
    try:
        r = db.connect().execute("SELECT text FROM ocr_text WHERE rowid=?", (asset_id,)).fetchone()
    except Exception:  # noqa: BLE001
        return ""
    return r["text"] if r else ""


def counts() -> dict:
    con = db.connect()
    try:
        return {"done": con.execute(f"SELECT COUNT(*) c FROM assets WHERE {db.VISIBLE} AND stack_primary=1 AND ocr_done!=0").fetchone()["c"],
                "pending": pending(), "with_text": con.execute("SELECT COUNT(*) c FROM ocr_text").fetchone()["c"]}
    except Exception:  # noqa: BLE001
        return {"done": 0, "pending": 0, "with_text": 0}
