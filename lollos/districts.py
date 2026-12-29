"""Quartieri delle foto dai confini veri di OpenStreetMap ("Roma – Rione Trastevere", "Praga – Josefov").

Per ogni città con abbastanza foto si chiede a OpenStreetMap (Nominatim + Overpass) l'elenco dei
quartieri con i loro confini: viaggia solo il nome della città e del paese, mai le coordinate delle
foto. I confini restano in cache sul Mac (GEO_DIR/quartieri) e si scaricano una volta sola; la foto
viene assegnata, qui in locale, al quartiere più piccolo che la contiene. Dove OpenStreetMap non ha
confini resta il quartiere più vicino di GeoNames (gazetteer.assign_districts).
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request

import numpy as np

from . import config, db, i18n

CACHE = config.GEO_DIR / "quartieri"
UA = {"User-Agent": "LollosFoto/1.0 (app locale per foto personali)"}
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]
MIN_PHOTOS = 5   # città con meno foto non valgono una richiesta
_ROMAN = re.compile(r"^(?:[IVXLC]+|\d+)\.?$")


def _get(url: str, data: bytes | None = None, timeout: int = 150):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _city_relation(city: str, country: str) -> int | None:
    time.sleep(1.1)  # Nominatim: al massimo una richiesta al secondo
    res = _get("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": f"{city}, {country}", "format": "jsonv2", "limit": 5, "accept-language": i18n.lang()}))
    for r in res:
        if r.get("osm_type") == "relation" and r.get("addresstype") in ("city", "town", "village", "municipality", "county", "state"):
            return int(r["osm_id"])
    return next((int(r["osm_id"]) for r in res if r.get("osm_type") == "relation"), None)


def _overpass(rid: int) -> list[dict]:
    q = f"""[out:json][timeout:180];area({3600000000 + rid})->.a;
(relation(area.a)["boundary"="administrative"]["admin_level"~"^(9|10|11)$"]["name"];
 relation(area.a)["place"~"^(suburb|quarter|neighbourhood)$"]["name"];
 way(area.a)["place"~"^(suburb|quarter|neighbourhood)$"]["name"];);
out geom;"""
    last = None
    for url in OVERPASS * 2:
        try:
            return _get(url, urllib.parse.urlencode({"data": q}).encode(), timeout=200)["elements"]
        except Exception as e:  # noqa: BLE001  (server occupato: provo il successivo)
            last = e
            time.sleep(4)
    raise RuntimeError(i18n.t("OpenStreetMap non risponde: {error}", error=last))


def _rings(el: dict) -> list[list[tuple[float, float]]]:
    """Anelli esterni (lon, lat) di una relazione o di una via chiusa."""
    if el["type"] == "way":
        g = [(p["lon"], p["lat"]) for p in el.get("geometry", [])]
        return [g] if len(g) >= 4 and g[0] == g[-1] else []
    segs = [[(p["lon"], p["lat"]) for p in m.get("geometry", [])] for m in el.get("members", [])
            if m.get("type") == "way" and m.get("role") in ("outer", "") and m.get("geometry")]
    rings: list[list[tuple[float, float]]] = []
    while segs:
        ring = segs.pop(0)
        changed = True
        while ring[0] != ring[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == ring[-1]:
                    ring += s[1:]
                elif s[-1] == ring[-1]:
                    ring += s[::-1][1:]
                elif s[-1] == ring[0]:
                    ring = s[:-1] + ring
                elif s[0] == ring[0]:
                    ring = s[::-1][:-1] + ring
                else:
                    continue
                segs.pop(i)
                changed = True
                break
        if len(ring) >= 4 and ring[0] == ring[-1]:
            rings.append(ring)
    return rings


def _label(tags: dict) -> str:
    """'Rione XIII Trastevere' -> 'Rione Trastevere'; 'Rione I Monti' -> 'Rione Monti'; altrimenti il nome."""
    name = tags.get(f"name:{i18n.lang()}") or tags["name"]
    prefix = tags.get("name:prefix", "")
    off = tags.get("official_name", "")
    if not prefix and off.endswith(tags["name"]) and off != tags["name"]:
        words = [w for w in off[: -len(tags["name"])].split() if not _ROMAN.match(w)]
        if 1 <= len(words) <= 2:
            prefix = " ".join(words)
    return f"{prefix} {name}".strip() if prefix and not name.lower().startswith(prefix.lower()) else name


def _city_shapes(city: str, country: str) -> list[dict]:
    """Quartieri di una città: [{label, rings, bbox, area}] (in cache dopo la prima volta)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    key = re.sub(r"[^a-z0-9]+", "-", f"{city}-{country}".lower()).strip("-")
    path = CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text())
    rid = _city_relation(city, country)
    shapes = []
    if rid:
        for el in _overpass(rid):
            tags = el.get("tags", {})
            if not tags.get("name"):
                continue
            for ring in _rings(el):
                arr = np.array(ring)
                lat0 = float(arr[:, 1].mean())
                x = arr[:, 0] * 111_320 * np.cos(np.radians(lat0))
                y = arr[:, 1] * 111_320
                area = float(abs(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1])) / 2)
                if area < 2_000:  # meno di un isolato: non è un quartiere
                    continue
                shapes.append({"label": _label(tags), "ring": [[round(a, 6), round(b, 6)] for a, b in ring],
                               "bbox": [float(arr[:, 1].min()), float(arr[:, 1].max()), float(arr[:, 0].min()), float(arr[:, 0].max())],
                               "area": area})
    path.write_text(json.dumps(shapes))
    return shapes


def _inside(lat: np.ndarray, lon: np.ndarray, ring: np.ndarray) -> np.ndarray:
    xs, ys = ring[:, 0], ring[:, 1]
    inside = np.zeros(len(lat), dtype=bool)
    j = len(xs) - 1
    for i in range(len(xs)):
        cross = ((ys[i] > lat) != (ys[j] > lat)) & (lon < (xs[j] - xs[i]) * (lat - ys[i]) / (ys[j] - ys[i] + 1e-15) + xs[i])
        inside ^= cross
        j = i
    return inside


def assign(progress=None, force: bool = False) -> dict:
    """Scarica (se servono) i confini e assegna il quartiere a ogni foto delle città con abbastanza foto."""
    con = db.connect()
    cities = con.execute(f"SELECT city, country, COUNT(*) c FROM assets WHERE {db.VISIBLE} AND lat IS NOT NULL"
                         " AND city IS NOT NULL GROUP BY city, country HAVING c >= ? ORDER BY c DESC", (MIN_PHOTOS,)).fetchall()
    sig = f"{','.join(f'{r['city']}:{r['c']}' for r in cities)}:v1"
    if not force and db.kv_get("osm_districts_sig") == sig:
        return {"rebuilt": False}
    done, assigned, failed = 0, 0, []
    for n, c in enumerate(cities, 1):
        if progress:
            progress(n, len(cities), c["city"])
        try:
            shapes = _city_shapes(c["city"], c["country"] or "")
        except Exception as e:  # noqa: BLE001  (senza internet: resta il quartiere di GeoNames)
            failed.append(c["city"])
            print(i18n.t("quartieri non scaricati per {city}: {error}", city=c["city"], error=e))
            continue
        if not shapes:
            continue
        rows = con.execute(f"SELECT id, lat, lon FROM assets WHERE {db.VISIBLE} AND lat IS NOT NULL AND city=? AND country IS ?",
                           (c["city"], c["country"])).fetchall()
        lat = np.array([r["lat"] for r in rows])
        lon = np.array([r["lon"] for r in rows])
        best = np.full(len(rows), -1)
        best_area = np.full(len(rows), np.inf)
        for k, sh in enumerate(shapes):
            b = sh["bbox"]
            sel = np.where((lat >= b[0]) & (lat <= b[1]) & (lon >= b[2]) & (lon <= b[3]) & (best_area > sh["area"]))[0]
            if not len(sel):
                continue
            hit = sel[_inside(lat[sel], lon[sel], np.array(sh["ring"]))]
            best[hit] = k
            best_area[hit] = sh["area"]
        upd = [(shapes[k]["label"], rows[i]["id"]) for i, k in enumerate(best) if k >= 0]
        con.executemany("UPDATE assets SET district=? WHERE id=?", upd)
        con.commit()
        assigned += len(upd)
        done += 1
    if not failed:
        db.kv_set("osm_districts_sig", sig)
    return {"cities": done, "assigned": assigned, "failed": failed}
