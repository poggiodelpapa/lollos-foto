"""Raggruppa i volti in persone.

Incrementale: i volti già assegnati restano dove sono (così nomi e correzioni manuali
sopravvivono), quelli nuovi vanno alla persona più simile oppure formano gruppi nuovi.
"""
from __future__ import annotations

import numpy as np

from . import config, db


def _similar_chunks(A: np.ndarray, B: np.ndarray, size: int = 1024):
    for s in range(0, len(A), size):
        yield s, A[s:s + size] @ B.T


# Un gruppo nuovo nasce solo da volti abbastanza grandi e nitidi: i volti piccoli o sfocati sullo sfondo
# (sconosciuti, statue, personaggi) hanno vettori poco affidabili che si somigliano tutti tra loro.
GROUP_MIN_SCORE = 0.72   # punteggio di rilevamento mediano del gruppo
GROUP_MIN_SIDE = 0.045   # lato mediano del volto, in frazione del lato lungo della foto


def _weak(scores: np.ndarray, sides: np.ndarray) -> bool:
    return float(np.median(scores)) < GROUP_MIN_SCORE or float(np.median(sides)) < GROUP_MIN_SIDE


def prune_weak() -> int:
    """Scioglie i gruppi senza nome fatti di volti piccoli o poco nitidi. I volti restano, senza persona."""
    con = db.connect()
    dissolved = 0
    for p in con.execute("SELECT id FROM people WHERE (name IS NULL OR name='') AND hidden=0").fetchall():
        r = con.execute("SELECT f.score, f.x1, f.x2, f.y1, f.y2, a.width, a.height FROM faces f JOIN assets a ON a.id=f.asset_id"
                        " WHERE f.person_id=? AND f.locked=0", (p["id"],)).fetchall()
        if not r:
            continue
        sides = np.array([_side(x) for x in r])
        if _weak(np.array([x["score"] for x in r]), sides):
            con.execute("UPDATE faces SET person_id=NULL WHERE person_id=? AND locked=0", (p["id"],))
            dissolved += 1
    con.commit()
    refresh_covers()
    return dissolved


def _side(r) -> float:
    w, h = r["width"] or 1, r["height"] or 1
    return max((r["x2"] - r["x1"]) * w, (r["y2"] - r["y1"]) * h) / max(w, h)


def cluster() -> dict:
    cfg = config.load()
    thr, min_cluster, min_score = cfg["face_similarity"], cfg["face_min_cluster"], cfg["face_min_score"]
    con = db.connect()
    rows = con.execute(
        "SELECT f.id, f.vec, f.person_id, f.locked, f.score, f.x1, f.x2, f.y1, f.y2, a.width, a.height"
        " FROM faces f JOIN assets a ON a.id=f.asset_id"
        f" WHERE a.{db.VISIBLE.replace(' AND ', ' AND a.')}").fetchall()
    if not rows:
        return {"faces": 0, "people": 0}
    ids = np.array([r["id"] for r in rows])
    V = np.stack([np.frombuffer(r["vec"], dtype=np.float32) for r in rows])
    person = np.array([r["person_id"] or 0 for r in rows])
    free = np.array([(not r["person_id"]) and (not r["locked"]) and r["score"] >= min_score for r in rows])

    def assign_to_known() -> int:
        known, todo = np.where(person > 0)[0], np.where(free & (person == 0))[0]
        if not len(known) or not len(todo):
            return 0
        n = 0
        for s, sims in _similar_chunks(V[todo], V[known]):
            best = sims.argmax(1)
            ok = sims[np.arange(len(best)), best] >= thr
            sel = todo[s:s + len(best)][ok]
            person[sel] = person[known[best[ok]]]
            n += len(sel)
        return n

    assigned = assign_to_known()

    # DBSCAN sui volti rimasti: i "nuclei" hanno almeno min_cluster vicini; i nuclei vicini si uniscono.
    todo = np.where(free & (person == 0))[0]
    created = 0
    if len(todo) >= min_cluster:
        U = V[todo]
        n = len(U)
        degree = np.zeros(n, dtype=np.int32)
        top_idx = np.zeros((n, 16), dtype=np.int32)
        top_sim = np.zeros((n, 16), dtype=np.float32)
        k = min(16, n)
        for s, sims in _similar_chunks(U, U):
            degree[s:s + len(sims)] = (sims >= thr).sum(1)
            part = np.argpartition(-sims, k - 1, axis=1)[:, :k]
            top_idx[s:s + len(sims), :k] = part
            top_sim[s:s + len(sims), :k] = np.take_along_axis(sims, part, axis=1)
        core = degree >= min_cluster
        parent = np.arange(n)

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        for i in np.where(core)[0]:
            for j, sm in zip(top_idx[i, :k], top_sim[i, :k]):
                if sm >= thr and core[j]:
                    ra, rb = find(i), find(int(j))
                    if ra != rb:
                        parent[rb] = ra
        label = np.full(n, -1)
        for i in np.where(core)[0]:
            label[i] = find(i)
        for i in np.where(~core)[0]:  # volti di bordo: seguono il nucleo più simile
            for j, sm in sorted(zip(top_idx[i, :k], top_sim[i, :k]), key=lambda t: -t[1]):
                if sm >= thr and core[j]:
                    label[i] = label[j]
                    break
        for lab in np.unique(label[label >= 0]):
            members = todo[label == lab]
            if len(members) < min_cluster:
                continue
            if _weak(np.array([rows[i]["score"] for i in members]), np.array([_side(rows[i]) for i in members])):
                continue
            pid = con.execute("INSERT INTO people(name) VALUES(NULL)").lastrowid
            person[members] = pid
            created += 1

    changed = [(int(p), int(i)) for i, p, r in zip(ids, person, rows) if p and p != (r["person_id"] or 0)]
    con.executemany("UPDATE faces SET person_id=? WHERE id=?", changed)
    con.commit()
    refresh_covers()
    return {"faces": len(rows), "assigned": assigned, "new_people": created}


def refresh_covers(all_auto: bool = False) -> None:
    """Sceglie la copertina (il volto più grande e nitido) e toglie le persone rimaste vuote.

    Una copertina scelta a mano (cover_manual=1) resta finché quel volto appartiene alla persona.
    """
    con = db.connect()
    con.execute("DELETE FROM people WHERE id NOT IN (SELECT DISTINCT person_id FROM faces WHERE person_id IS NOT NULL)")
    con.execute("UPDATE people SET cover_manual=0 WHERE cover_manual=1 AND cover_face_id NOT IN"
                " (SELECT id FROM faces WHERE person_id = people.id)")
    con.execute(
        "UPDATE people SET cover_face_id = ("
        "  SELECT f.id FROM faces f WHERE f.person_id = people.id"
        "  ORDER BY f.score * MIN(0.5, (f.x2 - f.x1)) DESC LIMIT 1)"
        " WHERE cover_manual=0 AND (? OR cover_face_id IS NULL OR cover_face_id NOT IN"
        " (SELECT id FROM faces WHERE person_id = people.id))", (1 if all_auto else 0,))
    con.commit()


def merge(target: int, sources: list[int]) -> None:
    con = db.connect()
    for s in sources:
        if s == target:
            continue
        con.execute("UPDATE faces SET person_id=? WHERE person_id=?", (target, s))
        con.execute("DELETE FROM people WHERE id=?", (s,))
    con.commit()
    refresh_covers()


def reset_unnamed() -> None:
    """Scioglie i gruppi senza nome (per rifare il raggruppamento con soglie diverse)."""
    con = db.connect()
    con.execute("UPDATE faces SET person_id=NULL WHERE locked=0 AND person_id IN"
                " (SELECT id FROM people WHERE name IS NULL OR name='')")
    con.commit()
    refresh_covers()
