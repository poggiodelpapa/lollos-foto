"""Indice in memoria dei vettori delle foto per la ricerca smart."""
from __future__ import annotations

import threading

import numpy as np

from . import db

_lock = threading.Lock()
_state = {"version": 0, "loaded": -1, "ids": np.zeros(0, dtype=np.int64), "mat": np.zeros((0, 1), dtype=np.float32)}


def invalidate() -> None:
    _state["version"] += 1


def matrix() -> tuple[np.ndarray, np.ndarray]:
    with _lock:
        if _state["loaded"] != _state["version"]:
            version = _state["version"]
            rows = db.connect().execute(
                "SELECT e.asset_id, e.vec FROM embeddings e JOIN assets a ON a.id=e.asset_id"
                " WHERE a.hidden=0 AND a.missing=0 AND a.stack_primary=1").fetchall()
            if rows:
                _state["ids"] = np.array([r["asset_id"] for r in rows], dtype=np.int64)
                _state["mat"] = np.stack([np.frombuffer(r["vec"], dtype=np.float32) for r in rows])
            else:
                _state["ids"], _state["mat"] = np.zeros(0, dtype=np.int64), np.zeros((0, 1), dtype=np.float32)
            _state["loaded"] = version
        return _state["ids"], _state["mat"]


def by_text(vec: np.ndarray, limit: int = 300) -> list[tuple[int, float]]:
    """Foto più pertinenti per un vettore di testo, dalla più simile."""
    ids, mat = matrix()
    if not len(ids):
        return []
    sims = mat @ vec
    order = np.argsort(-sims)[:limit]
    top = float(sims[order[0]])
    # tengo solo ciò che è ragionevolmente vicino al miglior risultato
    floor = max(top - 0.06, top * 0.45)
    return [(int(ids[i]), float(sims[i])) for i in order if sims[i] >= floor]


def similar_to(asset_id: int, limit: int = 120) -> list[int]:
    ids, mat = matrix()
    pos = np.where(ids == asset_id)[0]
    if not len(pos):
        return []
    sims = mat @ mat[pos[0]]
    return [int(ids[i]) for i in np.argsort(-sims)[1:limit + 1]]


def near_duplicates(threshold: float = 0.965, window_s: int = 30) -> list[list[int]]:
    """Gruppi di foto quasi identiche: molto simili e scattate a pochi secondi di distanza."""
    ids, mat = matrix()
    if len(ids) < 2:
        return []
    ts = {r["id"]: r["taken_ts"] or 0 for r in db.connect().execute("SELECT id, taken_ts FROM assets")}
    order = np.argsort([ts.get(int(i), 0) for i in ids])
    ids_o, mat_o = ids[order], mat[order]
    t = np.array([ts.get(int(i), 0) for i in ids_o])
    groups, cur = [], [0]
    for i in range(1, len(ids_o)):
        j = cur[-1]
        if t[i] - t[j] <= window_s and float(mat_o[i] @ mat_o[j]) >= threshold:
            cur.append(i)
        else:
            if len(cur) > 1:
                groups.append([int(ids_o[k]) for k in cur])
            cur = [i]
    if len(cur) > 1:
        groups.append([int(ids_o[k]) for k in cur])
    return groups
