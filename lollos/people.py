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


def iou(a, b) -> float:
    """Sovrapposizione tra due riquadri (x1, y1, x2, y2) nella stessa scala."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _find_in_region(im, box):
    """Cerca un volto dentro il riquadro disegnato a mano, con una soglia più bassa di quella automatica.

    Restituisce (riquadro in pixel di `im`, punteggio, vettore) oppure None se lì non si vede un volto
    (di spalle, coperto, troppo piccolo) o se i modelli non sono pronti.
    """
    from PIL import Image

    from . import ml
    if not ml.available():
        return None
    x1, y1, x2, y2 = box
    side = max(x2 - x1, y2 - y1)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    w, h = im.size
    l, t = int(max(0, cx - side)), int(max(0, cy - side))
    r, b = int(min(w, cx + side)), int(min(h, cy + side))
    if r - l < 8 or b - t < 8:
        return None
    crop = im.crop((l, t, r, b))
    k = max(1.0, 320 / max(crop.size))  # volti minuscoli: li ingrandisco perché il rilevatore li veda
    if k > 1:
        crop = crop.resize((round(crop.width * k), round(crop.height * k)), Image.BICUBIC)
    try:
        f = ml.faces()
        boxes, scores, kpss = f.detect(crop, 0.3)
        best = None
        for bb, sc, kp in zip(boxes, scores, kpss):
            full = (bb[0] / k + l, bb[1] / k + t, bb[2] / k + l, bb[3] / k + t)
            fcx, fcy = (full[0] + full[2]) / 2, (full[1] + full[3]) / 2
            if not (x1 <= fcx <= x2 and y1 <= fcy <= y2):  # il volto deve stare nel riquadro disegnato
                continue
            if best is None or sc > best[1]:
                best = (full, float(sc), kp)
        if best is None:
            return None
        return best[0], best[1], f.embed(crop, best[2])
    except Exception:  # noqa: BLE001  (modello occupato o non caricabile: il volto si aggiunge lo stesso)
        return None


def add_manual(asset_id: int, im, box_norm: tuple[float, float, float, float], person_id: int) -> dict:
    """Aggiunge a mano un volto (o una persona di spalle) a una foto e lo assegna alla persona.

    Se nel riquadro si trova un volto, si usa il suo riquadro preciso e il suo vettore, così la persona
    aiuta anche a riconoscere i volti futuri. Altrimenti il volto resta solo come etichetta: vettore nullo,
    che non somiglia a nessuno e quindi non sposta il raggruppamento.
    """
    from . import media
    w, h = im.size
    box = (box_norm[0] * w, box_norm[1] * h, box_norm[2] * w, box_norm[3] * h)
    found = _find_in_region(im, box)
    if found:
        box, score, vec = found
    else:
        score, vec = 0.0, np.zeros(512, dtype=np.float32)
    box = tuple(float(v) for v in box)  # numeri Python: quelli di numpy SQLite li salverebbe come byte
    nb = (max(0.0, box[0] / w), max(0.0, box[1] / h), min(1.0, box[2] / w), min(1.0, box[3] / h))
    con = db.connect()
    fid = con.execute(
        "INSERT INTO faces(asset_id, x1, y1, x2, y2, score, vec, person_id, locked) VALUES(?,?,?,?,?,?,?,?,1)",
        (asset_id, *nb, score, vec.tobytes(), person_id)).lastrowid
    media.save_face_crop(im, box, fid)
    con.commit()
    refresh_covers()
    return {"face_id": fid, "person_id": person_id, "detected": found is not None}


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
