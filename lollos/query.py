"""Capisce la ricerca prima di passarla al modello visivo.

Una query come "pizza napoli 2024" viene scomposta: "napoli" è un luogo, "2024" un anno,
e solo "pizza" viene cercato per contenuto, dentro le foto che rispettano i filtri.
Nomi di quartieri, stazioni e monumenti ("Tiburtina", "Navona") diventano ricerche per
vicinanza. La somiglianza visiva resta per ciò che non è un nome noto.
"""
from __future__ import annotations

import re

import numpy as np

from . import config, dates, db, gazetteer, geo, i18n, maps, ml, ocr, search, tags, vocab
from .gazetteer import norm

_VIDEO, _SCREEN, _FAV = ("kind", "video", "Video"), ("subtype", "screenshot", "Screenshot"), ("favorite", 1, "Preferiti")
KIND_WORDS = {
    "it": {"video": _VIDEO, "filmato": _VIDEO, "filmati": _VIDEO, "screenshot": _SCREEN, "preferiti": _FAV, "preferite": _FAV},
    "en": {"video": _VIDEO, "videos": _VIDEO, "screenshot": _SCREEN, "screenshots": _SCREEN, "favourites": _FAV,
           "favorites": _FAV, "favourite": _FAV, "favorite": _FAV}}
# parole che da sole non dicono cosa cercare
FILLERS = {"it": {"a", "ad", "al", "alla", "allo", "ai", "agli", "alle", "di", "da", "del", "della", "dello", "dei",
          "degli", "delle", "in", "nel", "nella", "nello", "nei", "con", "e", "ed", "il", "lo", "la", "i",
          "gli", "le", "un", "uno", "una", "su", "sul", "sulla", "per", "foto", "fotografie", "immagini"},
          "en": {"a", "an", "the", "in", "at", "on", "of", "from", "to", "by", "with", "and", "for", "near", "my", "me", "some",
                 "photo", "photos", "picture", "pictures", "pic", "pics", "image", "images"}}
# Parole comuni che compaiono in tanti nomi di luogo: da sole non bastano a dire "è un luogo".
GENERIC = {"mare", "lago", "monte", "monti", "montagna", "spiaggia", "chiesa", "stazione", "piazza", "museo",
           "parco", "ponte", "torre", "castello", "porto", "fiume", "isola", "giardino", "teatro", "stadio",
           "mercato", "scuola", "universita", "cimitero", "tempio", "villa", "palazzo", "fontana", "arco",
           "porta", "duomo", "basilica", "cattedrale", "santuario", "abbazia", "monastero", "aeroporto",
           "metro", "grotta", "cascata", "bosco", "valle", "colle", "rocca", "borgo", "centro", "casa",
           "hotel", "via", "viale", "corso", "san", "santa", "santo", "sant", "citta", "paese", "terme",
           "biblioteca", "galleria", "cappella", "convento", "liceo", "istituto", "sole", "neve", "cielo",
           "notte", "strada", "treno", "campo", "vecchio", "nuovo", "grande", "piccolo", "alto", "rosso"}
# in inglese si aggiungono: i nomi di luogo restano in italiano anche lì ("Piazza Navona")
GENERIC_EN = {"sea", "lake", "mount", "mountain", "mountains", "beach", "church", "station", "square", "museum", "park", "bridge",
              "tower", "castle", "harbour", "harbor", "port", "river", "island", "garden", "gardens", "theatre", "theater",
              "stadium", "market", "school", "university", "cemetery", "temple", "palace", "fountain", "arch", "gate",
              "cathedral", "sanctuary", "abbey", "monastery", "airport", "subway", "cave", "waterfall", "wood", "woods",
              "valley", "hill", "village", "center", "centre", "house", "street", "road", "avenue", "saint", "st", "city",
              "town", "country", "library", "gallery", "chapel", "institute", "sun", "snow", "sky", "night", "train", "field",
              "old", "new", "big", "small", "high", "red"}


def _filler() -> set[str]:
    return FILLERS[i18n.lang()]


def _generic() -> set[str]:
    return GENERIC | GENERIC_EN if i18n.lang() == "en" else GENERIC


def _place_names() -> dict[str, list[tuple[str, str, str]]]:
    """nome normalizzato -> [(colonna, valore, paese)] per città, regioni e paesi presenti in libreria, con il nome
    che hanno nella lingua dell'app o nell'altra ("rome" e "roma")."""
    out: dict[str, list] = {}
    con = db.connect()
    for col in ("city", "admin", "country"):
        for r in con.execute(f"SELECT DISTINCT {col} v, country FROM assets WHERE {db.VISIBLE} AND {col} IS NOT NULL AND {col} != ''"):
            for name in (r["v"], *geo.other_names(r["v"])):
                opts = out.setdefault(norm(name), [])
                if not any(x[0] == col and x[1] == r["v"] for x in opts):
                    opts.append((col, r["v"], r["country"]))
    return out


def _people() -> list[tuple[int, str, list[str]]]:
    return [(r["id"], r["name"], norm(r["name"]).split()) for r in db.connect().execute(
        "SELECT id, name FROM people WHERE name IS NOT NULL AND name != ''")]


def parse(q: str) -> dict:
    spans, q = dates.parse(q)   # date in ogni forma: "27 marzo 2025", "27/3/25", "estate 2024", "ieri"…
    tokens = norm(q).split()
    used = [False] * len(tokens)
    filters: list[dict] = [sp.as_filter() for sp in spans]
    kinds, filler, generic = KIND_WORDS[i18n.lang()], _filler(), _generic()
    named: list[str] = []   # parole che sono nomi propri (persone, luoghi): si cercano anche come testo scritto

    for i, t in enumerate(tokens):
        if t in kinds:
            col, val, label = kinds[t]
            filters.append({"type": col, "value": val, "label": i18n.t(label)})
            used[i] = True

    # persone: nome completo, oppure il solo primo nome
    for pid, name, parts in _people():
        n = len(parts)
        for i in range(len(tokens) - n + 1):
            if not any(used[i:i + n]) and tokens[i:i + n] == parts:
                filters.append({"type": "person", "value": pid, "label": name})
                used[i:i + n] = [True] * n
                named += parts
                break
        else:
            for i, t in enumerate(tokens):
                if not used[i] and t == parts[0] and len(t) >= 3:
                    filters.append({"type": "person", "value": pid, "label": name})
                    used[i] = True
                    named.append(t)
                    break

    # città, regioni, paesi: la sequenza di parole più lunga che corrisponde a un nome
    places = _place_names()
    for n in (4, 3, 2, 1):
        for i in range(len(tokens) - n + 1):
            if any(used[i:i + n]):
                continue
            key = " ".join(tokens[i:i + n])
            if key in places:
                opts = places[key]
                col = next((c for c in ("city", "admin", "country") if any(o[0] == c for o in opts)), None)
                val = next(o[1] for o in opts if o[0] == col)
                filters.append({"type": col, "value": val, "label": val})
                used[i:i + n] = [True] * n
                named += tokens[i:i + n]

    rest = [t for t, u in zip(tokens, used) if not u]
    while rest and rest[0] in filler:   # "tramonto a [bracciano]" -> "tramonto"
        rest.pop(0)
    while rest and rest[-1] in filler:
        rest.pop()
    content = [t for t in rest if t not in filler]
    # una "cosa" del dizionario (gatti, pizza, tramonti…), se è tutto ciò che resta da cercare
    thing = None
    key = vocab.find(" ".join(rest)) or vocab.find(" ".join(content))
    if key:
        thing = {"type": "thing", "value": key, "label": vocab.describe(key)["label"]}
    distinctive = [t for t in content if t not in generic and len(t) >= 3 and not t.isdigit()]
    return {"filters": filters, "text": " ".join(rest if content else []), "content": content,
            "distinctive": distinctive, "thing": thing, "named": named}


def _filtered_ids(filters: list[dict]) -> set[int] | None:
    """Foto che rispettano tutti i filtri; None se non ci sono filtri."""
    if not filters:
        return None
    con = db.connect()
    where, args = [f"{db.VISIBLE.replace('hidden', 'a.hidden').replace('missing', 'a.missing')}", "a.stack_primary=1"], []
    people = []
    by_type: dict[str, list] = {}
    spans = []
    for f in filters:
        if f["type"] == "person":
            people.append(f["value"])
        elif f["type"] == "date":
            start, end, every = f["value"]
            spans.append(dates.Span(tuple(start), tuple(end), f["label"], every))
        else:
            by_type.setdefault(f["type"], []).append(f["value"])
    for t, vals in by_type.items():
        marks = ",".join("?" * len(vals))
        if t == "year":
            where.append(f"CAST(strftime('%Y', a.taken_at) AS INTEGER) IN ({marks})")
        elif t == "month":
            where.append(f"CAST(strftime('%m', a.taken_at) AS INTEGER) IN ({marks})")
        else:  # city, admin, country, kind, subtype, favorite
            where.append(f"a.{t} IN ({marks})")
        args += vals
    if spans:  # più date nominate valgono in alternativa ("natale 2023 natale 2024")
        parts = [sp.sql() for sp in spans]
        where.append("(" + " OR ".join(p[0] for p in parts) + ")")
        args += [a for p in parts for a in p[1]]
    for pid in people:  # tutte le persone nominate devono comparire nella foto
        where.append("a.id IN (SELECT asset_id FROM faces WHERE person_id=?)")
        args.append(pid)
    return {r["id"] for r in con.execute(f"SELECT a.id FROM assets a WHERE {' AND '.join(where)}", args)}


def _main_place(ids) -> tuple[str, str]:
    """Città e quartiere più frequenti tra le foto date."""
    ids = list(ids)[:2000]
    if not ids:
        return "", ""
    marks = ",".join("?" * len(ids))
    r = db.connect().execute(f"SELECT city, district, COUNT(*) c FROM assets WHERE id IN ({marks}) AND city IS NOT NULL"
                             " GROUP BY city, district ORDER BY c DESC LIMIT 1", ids).fetchone()
    return (r["city"] or "", r["district"] or "") if r else ("", "")


def _online_places(text: str, filters: list[dict], allowed: set[int] | None, skip: list[str],
                   distinctive: list[str]) -> list[dict]:
    """Luoghi trovati dal servizio di mappe che hanno foto vicine (il confronto con le foto avviene sul Mac)."""
    con = db.connect()
    ccs = [r["cc"] for r in con.execute(f"SELECT cc, COUNT(*) c FROM assets WHERE {db.VISIBLE} AND cc IS NOT NULL"
                                        " GROUP BY cc ORDER BY c DESC LIMIT 20")]
    city = next((f["label"] for f in filters if f["type"] in ("city", "admin")), "")
    ids, plat, plon = gazetteer.photo_points()
    want = [t for t in norm(text).split() if t not in _filler()]
    seen = {norm(x) for x in skip}

    def label_for(p: dict) -> str | None:
        """Il nome che contiene tutte le parole cercate: il luogo stesso o la via/piazza del suo indirizzo."""
        parts = [p["name"]] + [a.strip() for a in p.get("address", "").split(",")[1:3]]
        for part in parts:
            words = norm(part).split()
            if all(any(w2.startswith(w) for w2 in words) for w in want):
                return re.sub(r"\s*\([^)]*\)", "", part).strip()  # "San Donato (MI)" -> "San Donato"
        return None

    def collect(query: str) -> list[dict]:
        try:
            found = maps.lookup(query, ccs)
        except Exception as e:  # noqa: BLE001  (senza internet si resta sulla ricerca locale)
            print(i18n.t("ricerca luoghi online non riuscita: {error}", error=e))
            return []
        out: list[dict] = []
        for p in found:
            label = label_for(p)
            if not label or norm(label) in seen:
                continue
            hit = {int(i) for i in maps.photos_in(p, ids, plat, plon)}
            if allowed is not None:
                hit &= allowed
            if not hit:
                continue
            prev = next((o for o in out if norm(o["label"]) == norm(label)), None)
            if prev:  # stesso nome (la stazione e i suoi ingressi, la piazza e la via omonime): si fondono
                prev["ids"] = _by_date(set(prev["ids"]) | hit)
                continue
            out.append({"key": f"map{len(out)}", "label": label, "kind": p.get("kind", ""), "online": maps.provider(),
                        "address": p.get("address", ""), "ids": _by_date(hit), "grouped": True,
                        "lat": p["lat"], "lon": p["lon"]})
        return out

    out = collect(f"{text} {city}".strip())
    if not out and distinctive and " ".join(distinctive) != norm(text):
        # "piazza garibaldi" non trova la "Piazza Giuseppe Garibaldi": riprovo con le sole parole distintive
        out = collect(f"{' '.join(distinctive)} {city}".strip())
    for o in out:
        o["city"], o["district"] = _main_place(o["ids"])
    return out[:4]


def _by_date(ids) -> list[int]:
    ids = list(ids)
    if not ids:
        return []
    ts = {r["id"]: r["taken_ts"] or 0 for r in db.connect().execute("SELECT id, taken_ts FROM assets")}
    return sorted(ids, key=lambda i: -ts.get(i, 0))


def _content(text: str, allowed: set[int] | None, limit: int = 120) -> tuple[list[int], float]:
    """Foto più simili al testo (dalla più pertinente) e fiducia del modello sul primo risultato (0..1)."""
    ids, mat = search.matrix()
    if not len(ids) or not ml.available():
        return [], 0.0
    sims = mat @ ml.clip().embed_text(text)
    if allowed is not None:
        mask = np.fromiter((int(i) in allowed for i in ids), dtype=bool, count=len(ids))
        if not mask.any():
            return [], 0.0
        sims = np.where(mask, sims, -1.0)
    order = np.argsort(-sims)[:limit]
    top = float(sims[order[0]])
    # dentro un filtro già stretto si può essere più larghi; altrimenti solo ciò che è vicino al migliore
    floor = max(top - (4.5 if allowed is not None else 3.5) / ml.CLIP_SCALE, top * 0.72)
    conf = ml.confidence(top)
    return [int(ids[i]) for i in order if sims[i] >= floor], conf


def run(q: str, content_only: bool = False) -> dict:
    con = db.connect()
    q = q.strip()
    # sembra un nome di file (PXL_2026..., IMG-2024..., .jpg): niente interpretazione
    looks_like_file = " " not in q and (any(c in q for c in "_.") or (any(c.isdigit() for c in q) and any(c.isalpha() for c in q)))
    plain = content_only or looks_like_file
    parsed = {"filters": [], "text": "" if looks_like_file else q, "content": [] if looks_like_file else norm(q).split(),
              "distinctive": []} if plain else parse(q)
    filters, text = parsed["filters"], parsed["text"]
    thing = parsed.get("thing")
    allowed = _filtered_ids(filters)
    t_, generic = i18n.t, _generic()
    tabs: list[dict] = []
    default = None

    # Ordine fisso, dal più certo al meno certo: filtri capiti, categoria, luogo, testo scritto, somiglianza.
    if not looks_like_file:
        only_filters = allowed is not None and not parsed["content"]
        if only_filters:
            tabs.append({"key": "filter", "label": t_("Tutte"), "ids": _by_date(allowed), "grouped": True})
        elif not content_only:
            if thing:
                tags.ensure()
                tagged = set(tags.ids_for(thing["value"]))
                if allowed is not None:
                    tagged &= allowed
                if tagged:
                    tabs.append({"key": "thing", "label": thing["label"], "ids": _by_date(tagged), "grouped": True})
                else:
                    thing["empty"] = True  # categoria nota, ma nessuna foto riconosciuta con certezza
            pois = []
            if parsed["distinctive"] and len(parsed["distinctive"]) == len([t for t in parsed["content"] if t not in generic]):
                # prima il nome intero ("san pietro"), poi solo le parole che lo distinguono ("stazione tiburtina")
                pois = gazetteer.find(parsed["content"]) or gazetteer.find(parsed["distinctive"])
            elif parsed["content"]:
                # parole comuni che sono anche il nome esatto di un quartiere ("Monti", "Prati"): anche il luogo
                pois = [p for p in gazetteer.find(parsed["content"]) if p["extra"] == 0 and p["kind"] == "quartiere"]
            for p in pois[:4]:
                if any(t.get("poi") and t["label"] == p["label"] and p["kind"] == "quartiere" for t in tabs):
                    continue  # due punti GeoNames per lo stesso quartiere
                if p["kind"] == "quartiere":
                    # stesse foto che nelle intestazioni dei giorni risultano "città – quartiere"
                    near = set(gazetteer.assets_in_district(p["name"], p["lat"], p["lon"]))
                else:
                    near = set(gazetteer.assets_near(p["lat"], p["lon"], p["radius"]))
                if allowed is not None:
                    near &= allowed
                if near:
                    c, d = _main_place(near)
                    if p["kind"] == "quartiere" and not (d or "").endswith(p["label"]):
                        d = p["label"]   # il quartiere cercato è lui ("Roma – Rione Trastevere")
                    tabs.append({"key": f"poi{p['id']}", "label": p["label"], "kind": p["kind"], "kind_label": p["kind_label"], "poi": p["id"],
                                 "city": c, "district": d,
                                 "ids": _by_date(near), "grouped": True, "lat": p["lat"], "lon": p["lon"]})
        # luoghi omonimi (il Rione Prati a Roma e il paese di Prati): si distinguono con la città
        poi_tabs = [t for t in tabs if t.get("poi")]
        for t in poi_tabs:
            if t.get("city") and sum(o["label"] == t["label"] for o in poi_tabs) > 1:
                t["label"] = f"{t['label']} · {t['city']}" if t["kind"] != "quartiere" else (t.get("district") or t["label"])
        # testo scritto nelle foto (cartelli, targhe, biglietti, schermate)
        text_tab = None
        if not content_only:
            # un nome proprio cercato da solo ("Rivoli") vale anche come scritta; "roma 2024" no
            words = parsed["content"] or (parsed.get("named") if len(filters) == 1 else [])
            found, fuzzy = ocr.find(words, allowed if parsed["content"] else None) if words else ([], [])
            if found:
                text_tab = {"key": "text", "label": t_("Testo nelle foto"), "ids": found, "grouped": True, "fuzzy": fuzzy}
        cids, conf = _content(text, allowed) if text and not only_filters else ([], 0.0)
        # nomi che l'app non conosce ("Garibaldi", "via Toledo"): li chiedo al servizio di mappe
        online: list[dict] = []
        if (not content_only and not thing and parsed["distinctive"] and not any(t.get("poi") for t in tabs)
                and config.load().get("maps_online", True)):
            online = _online_places(text, filters, allowed, [f["label"] for f in filters], parsed["distinctive"])
        # se il modello visivo è molto sicuro ("bicicletta"), l'aspetto viene prima di un luogo omonimo
        visual_first = conf >= 0.6 and not any(t in generic for t in parsed["content"])
        if not visual_first:
            tabs += online
        # un nome comune del dizionario ("cane", "pizza") cerca prima l'aspetto; un nome proprio prima la scritta
        if text_tab and not thing:
            tabs.append(text_tab)
        if cids:
            tabs.append({"key": "content", "label": t_("Simili per contenuto") if len(tabs) else t_("Per contenuto"),
                         "ids": cids, "grouped": False, "confidence": round(conf, 3)})
        if visual_first:
            tabs += online
        if text_tab and thing:
            tabs.append(text_tab)

    # nomi di file e cartelle
    if len(q) >= 3 and not content_only and (looks_like_file or not any(t["ids"] for t in tabs)):
        like = f"%{q}%"
        named = [r["id"] for r in con.execute(
            f"SELECT id FROM assets WHERE {db.VISIBLE} AND stack_primary=1 AND (name LIKE ? OR folder LIKE ?)"
            " ORDER BY taken_ts DESC LIMIT 500", (like, like))]
        if named:
            tabs.append({"key": "names", "label": t_("Nomi di file e cartelle"), "ids": named, "grouped": True})

    # suggerimenti: persone e luoghi il cui nome contiene il testo (anche solo in parte)
    nq = norm(q)
    people = [dict(r) for r in con.execute(
        "SELECT p.id, p.name, p.cover_face_id, COUNT(DISTINCT f.asset_id) count FROM people p JOIN faces f ON f.person_id=p.id"
        " WHERE p.name IS NOT NULL AND p.name != '' GROUP BY p.id") if nq and nq in norm(r["name"])]
    places = []
    if nq and len(nq) >= 3:
        for col, kind in (("city", "city"), ("admin", "admin"), ("country", "country")):
            for r in con.execute(
                    f"SELECT {col} name, country, COUNT(*) count FROM assets WHERE {db.VISIBLE} AND stack_primary=1"
                    f" AND {col} IS NOT NULL AND {col} != '' GROUP BY {col}" + (", country" if kind != "country" else "")):
                if nq in norm(r["name"]):
                    places.append({"kind": kind, "name": r["name"], "country": r["country"], "count": r["count"]})
        places.sort(key=lambda p: (-(norm(p["name"]) == nq), -p["count"]))
    return {"query": q, "understood": filters + ([thing] if thing else []), "text": "" if thing else text, "tabs": tabs,
            "default": default or (tabs[0]["key"] if tabs else None),
            "people": people, "places": places[:6], "smart": ml.available(), "content_only": content_only}
