"""Etichetta le foto con le categorie del dizionario (vocab.py).

Per ogni foto si confronta il suo vettore con quello di ogni categoria. Una categoria viene
assegnata solo se è tra le più adatte *per quella foto* (in gara con tutte le altre) e se la
somiglianza supera una soglia: così una foto piena di testo diventa "Documenti" o "Appunti"
invece di rispondere a qualsiasi parola. Soglie tarate guardando i risultati su foto reali.
"""
from __future__ import annotations

import hashlib

import numpy as np

from . import config, db, ml, search, vocab

SCALE = ml.CLIP_SCALE  # scala propria del modello
MIN_SIM = 0.082       # somiglianza minima
MIN_SHARE = 0.08      # quota minima nella gara tra categorie
TOP_RANK = 4          # deve essere tra le prime 4 categorie della foto…
STRONG_SIM = 0.112    # …oppure avere una somiglianza molto alta (ed essere tra le prime 8)
PRESENT_SIM = 0.102   # una categoria esiste in libreria solo se almeno una foto arriva qui


def _signature() -> str:
    raw = repr([(c["key"], c["prompts"]) for c in vocab.CONCEPTS]) + f"|{ml.CLIP_MODEL}|{vocab.VERSION}|{MIN_SIM}|{MIN_SHARE}|{TOP_RANK}|{STRONG_SIM}|{PRESENT_SIM}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def _concept_matrix() -> np.ndarray:
    """Un vettore per categoria: media delle sue descrizioni (calcolato una volta, poi su disco)."""
    sig = hashlib.sha1((ml.CLIP_MODEL + repr([c["prompts"] for c in vocab.CONCEPTS])).encode()).hexdigest()[:12]
    path = config.DATA_DIR / f"vocab-{sig}.npy"
    if path.exists():
        return np.load(path)
    clip = ml.clip()
    rows = []
    for c in vocab.CONCEPTS:
        v = np.mean([clip.embed_text(p) for p in c["prompts"]], axis=0)
        rows.append(v / np.linalg.norm(v))
    mat = np.stack(rows).astype(np.float32)
    for old in config.DATA_DIR.glob("vocab-*.npy"):
        old.unlink(missing_ok=True)
    np.save(path, mat)
    return mat


def ensure_table() -> None:
    con = db.connect()
    con.execute("CREATE TABLE IF NOT EXISTS asset_tags (asset_id INTEGER NOT NULL, tag TEXT NOT NULL,"
                " score REAL NOT NULL, PRIMARY KEY (asset_id, tag))")
    con.execute("CREATE INDEX IF NOT EXISTS asset_tags_tag ON asset_tags(tag)")
    con.commit()


def retag(force: bool = False) -> dict:
    """Riassegna le categorie a tutta la libreria. Pochi secondi: i vettori delle foto ci sono già."""
    ensure_table()
    if not ml.available():
        return {"tags": 0, "skipped": "modelli non disponibili"}
    ids, mat = search.matrix()
    con = db.connect()
    sig = f"{_signature()}:{len(ids)}:{int(ids.sum()) if len(ids) else 0}"
    if not force and db.kv_get("tags_sig") == sig:
        return {"tags": con.execute("SELECT COUNT(*) c FROM asset_tags").fetchone()["c"], "rebuilt": False}
    rows: list[tuple[int, str, float]] = []
    if len(ids):
        S = mat @ _concept_matrix().T
        P = np.exp(SCALE * (S - S.max(1, keepdims=True)))
        P /= P.sum(1, keepdims=True)
        rank = (-S).argsort(1).argsort(1)
        ok = ((rank < TOP_RANK) & (P > MIN_SHARE) & (S > MIN_SIM)) | ((S > STRONG_SIM) & (rank < 8))
        ok &= (S.max(0) >= PRESENT_SIM)[None, :]
        for a, k in zip(*np.nonzero(ok)):
            if vocab.CONCEPTS[k]["hidden"]:
                continue
            rows.append((int(ids[a]), vocab.CONCEPTS[k]["key"], float(S[a, k])))
    # segnali certi dai metadati: schermate e fotocamera frontale
    extra = {}
    for r in con.execute(f"SELECT id, subtype, lens FROM assets WHERE {db.VISIBLE} AND stack_primary=1"):
        if r["subtype"] == "screenshot":
            extra[(r["id"], "screenshot")] = 0.2
        if r["lens"] and "front" in r["lens"].lower():
            extra[(r["id"], "selfie")] = 0.2
    have = {(a, t) for a, t, _ in rows}
    rows += [(a, t, s) for (a, t), s in extra.items() if (a, t) not in have]
    con.execute("DELETE FROM asset_tags")
    con.executemany("INSERT OR REPLACE INTO asset_tags VALUES (?,?,?)", rows)
    con.commit()
    db.kv_set("tags_sig", sig)
    return {"tags": len(rows), "rebuilt": True,
            "categories": con.execute("SELECT COUNT(DISTINCT tag) c FROM asset_tags").fetchone()["c"]}


def ensure() -> None:
    try:
        retag()
    except Exception as e:  # noqa: BLE001
        print("etichettatura non riuscita:", e)


def listing() -> list[dict]:
    """Categorie presenti in libreria, con numero di foto e una copertina (la più rappresentativa)."""
    ensure_table()
    con = db.connect()
    out = []
    for r in con.execute(
            "SELECT t.tag, COUNT(*) count, (SELECT t2.asset_id FROM asset_tags t2 JOIN assets a2 ON a2.id=t2.asset_id"
            "  WHERE t2.tag=t.tag AND a2.hidden=0 AND a2.missing=0 AND a2.kind!='video' ORDER BY t2.score DESC LIMIT 1) cover"
            " FROM asset_tags t JOIN assets a ON a.id=t.asset_id WHERE a.hidden=0 AND a.missing=0 AND a.stack_primary=1"
            " GROUP BY t.tag"):
        c = vocab.BY_KEY.get(r["tag"])
        if c:
            out.append({"key": c["key"], "label": c["label"], "group": c["group"], "count": r["count"], "cover": r["cover"]})
    order = {c["key"]: i for i, c in enumerate(vocab.CONCEPTS)}
    out.sort(key=lambda t: order[t["key"]])
    return out


def ids_for(key: str) -> list[int]:
    ensure_table()
    return [r["asset_id"] for r in db.connect().execute(
        "SELECT t.asset_id FROM asset_tags t JOIN assets a ON a.id=t.asset_id WHERE t.tag=? AND a.hidden=0 AND a.missing=0"
        " AND a.stack_primary=1 ORDER BY a.taken_ts DESC", (key,))]


def of_asset(asset_id: int) -> list[dict]:
    ensure_table()
    return [{"key": r["tag"], "label": vocab.BY_KEY[r["tag"]]["label"]} for r in db.connect().execute(
        "SELECT tag FROM asset_tags WHERE asset_id=? ORDER BY score DESC", (asset_id,)) if r["tag"] in vocab.BY_KEY]
