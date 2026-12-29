"""Ricerca dei luoghi tramite un servizio di mappe: "Garibaldi", "via Toledo", "Castel Sant'Angelo"…

Quando la ricerca contiene un nome che l'app non riconosce da sola, lo chiede a OpenStreetMap
(Nominatim: gratuito, senza chiave).
Al servizio viaggia solo il testo cercato (ed eventualmente i paesi presenti in libreria, per non avere
risultati dall'altra parte del mondo): le coordinate delle foto restano sul Mac. Il confronto tra i
luoghi trovati e le foto si fa qui, in locale. Le risposte restano in cache nel database.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request

import numpy as np

from . import config, db, i18n

UA = "LollosFoto/1.0 (app locale per foto personali)"
_lock = threading.Lock()
_last_call = [0.0]

# margine attorno alla forma del luogo (metri) e raggio per i luoghi che sono solo un punto
POINT_RADIUS = {"house": 60, "building": 80, "amenity": 120, "shop": 80, "tourism": 200, "historic": 200,
                "leisure": 250, "railway": 300, "highway": 60, "place": 700, "natural": 800, "boundary": 0}
KIND_RADIUS = {"station": 250, "halt": 150, "stop": 120, "subway_entrance": 120, "platform": 100, "bus_stop": 60,
               "tram_stop": 60, "bus_station": 120, "neighbourhood": 600, "quarter": 900, "suburb": 1500,
               "square": 80, "pedestrian": 60, "attraction": 150, "museum": 120, "viewpoint": 150}
EDGE_MARGIN = 60


def ensure_table() -> None:
    con = db.connect()
    con.execute("CREATE TABLE IF NOT EXISTS maps_cache (q TEXT NOT NULL, provider TEXT NOT NULL, ts INTEGER NOT NULL,"
                " data TEXT NOT NULL, PRIMARY KEY (q, provider))")
    con.commit()


def provider() -> str:
    return "osm"


def _get(url: str, headers: dict | None = None, body: bytes | None = None) -> dict | list:
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=12) as r:
        return json.load(r)


def _osm(q: str, ccs: list[str]) -> list[dict]:
    # Nominatim chiede al massimo una richiesta al secondo
    with _lock:
        wait = 1.05 - (time.time() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
    params = {"q": q, "format": "jsonv2", "limit": "25", "polygon_geojson": "1", "polygon_threshold": "0.00005",
              "addressdetails": "1", "accept-language": i18n.lang(), "dedupe": "1"}
    if ccs:
        params["countrycodes"] = ",".join(c.lower() for c in ccs)
    data = _get("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params))
    out = []
    for d in data:
        a = d.get("address") or {}
        city = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or ""
        bbox = [float(x) for x in d.get("boundingbox", [])] or None  # [sud, nord, ovest, est]
        out.append({"name": d.get("name") or d.get("display_name", "").split(",")[0],
                    "address": d.get("display_name", ""), "city": city,
                    "kind": d.get("type", ""), "cls": d.get("category") or d.get("class", ""),
                    "lat": float(d["lat"]), "lon": float(d["lon"]), "bbox": bbox, "geom": d.get("geojson")})
    return out


def lookup(q: str, ccs: list[str]) -> list[dict]:
    """Luoghi che corrispondono al testo (dalla cache se già chiesti)."""
    ensure_table()
    prov = provider()
    key = q.strip().lower() if i18n.lang() == "it" else f"{i18n.lang()}:{q.strip().lower()}"   # i nomi arrivano tradotti
    con = db.connect()
    row = con.execute("SELECT data, ts FROM maps_cache WHERE q=? AND provider=?", (key, prov)).fetchone()
    if row and time.time() - row["ts"] < 180 * 86400:
        return json.loads(row["data"])
    res = _osm(q, ccs)
    con.execute("INSERT OR REPLACE INTO maps_cache VALUES (?,?,?,?)", (key, prov, int(time.time()), json.dumps(res)))
    con.commit()
    return res


# --------------------------------------------------------------------------- geometria (in locale)

def _xy(lat, lon, lat0, lon0):
    """Coordinate piane in metri attorno a (lat0, lon0)."""
    k = 111_320.0
    return (np.asarray(lon) - lon0) * k * np.cos(np.radians(lat0)), (np.asarray(lat) - lat0) * k


def _seg_dist(px, py, ax, ay, bx, by):
    """Distanza di ogni punto (px, py) dal segmento più vicino tra quelli (ax,ay)-(bx,by)."""
    dx, dy = bx - ax, by - ay
    L2 = np.maximum(dx * dx + dy * dy, 1e-9)
    t = np.clip(((px[:, None] - ax) * dx + (py[:, None] - ay) * dy) / L2, 0, 1)
    qx, qy = ax + t * dx, ay + t * dy
    return np.sqrt((px[:, None] - qx) ** 2 + (py[:, None] - qy) ** 2).min(1)


def _inside_ring(px, py, rx, ry):
    inside = np.zeros(len(px), dtype=bool)
    j = len(rx) - 1
    for i in range(len(rx)):
        cond = ((ry[i] > py) != (ry[j] > py)) & (px < (rx[j] - rx[i]) * (py - ry[i]) / (ry[j] - ry[i] + 1e-12) + rx[i])
        inside ^= cond
        j = i
    return inside


def _rings(geom: dict) -> tuple[list, list, str]:
    """Anelli (poligoni) e linee della forma GeoJSON."""
    t, c = geom.get("type"), geom.get("coordinates")
    if t == "Polygon":
        return [c], [], t
    if t == "MultiPolygon":
        return list(c), [], t
    if t == "LineString":
        return [], [c], t
    if t == "MultiLineString":
        return [], list(c), t
    return [], [], t or ""


def photos_in(place: dict, ids: np.ndarray, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """Foto che cadono nel luogo: dentro la sua forma (o a pochi metri dal bordo), oppure vicino al punto."""
    if not len(ids):
        return ids
    lat0, lon0 = place["lat"], place["lon"]
    radius = KIND_RADIUS.get(place.get("kind", ""), POINT_RADIUS.get(place.get("cls", ""), 150))
    b = place.get("bbox")
    if b:  # scrematura veloce sul riquadro, con margine
        m = 0.003
        sel = (lat >= b[0] - m) & (lat <= b[1] + m) & (lon >= b[2] - m) & (lon <= b[3] + m)
    else:
        sel = np.abs(lat - lat0) < 0.02
    if not sel.any():
        return ids[:0]
    px, py = _xy(lat[sel], lon[sel], lat0, lon0)
    hit = np.zeros(len(px), dtype=bool)
    geom = place.get("geom")
    polys, lines, gtype = _rings(geom) if geom else ([], [], "")
    if polys:
        for poly in polys:
            outer = np.asarray(poly[0])
            rx, ry = _xy(outer[:, 1], outer[:, 0], lat0, lon0)
            inside = _inside_ring(px, py, rx, ry)
            for hole in poly[1:]:
                h = np.asarray(hole)
                hx, hy = _xy(h[:, 1], h[:, 0], lat0, lon0)
                inside &= ~_inside_ring(px, py, hx, hy)
            near = _seg_dist(px, py, rx[:-1], ry[:-1], rx[1:], ry[1:]) <= EDGE_MARGIN
            hit |= inside | near
    elif lines:
        for line in lines:
            ln = np.asarray(line)
            rx, ry = _xy(ln[:, 1], ln[:, 0], lat0, lon0)
            hit |= _seg_dist(px, py, rx[:-1], ry[:-1], rx[1:], ry[1:]) <= max(45, EDGE_MARGIN)
    else:
        hit = np.sqrt(px * px + py * py) <= radius
    return ids[sel][hit]


# --------------------------------------------------------------------------- indirizzo di una foto (a richiesta)
# È l'unico caso in cui a OpenStreetMap viaggiano le coordinate di una foto: solo quando l'utente preme
# "Mostra indirizzo" nel pannello informazioni, e solo per quella foto. Il risultato resta salvato sul Mac.

def ensure_address_table() -> None:
    con = db.connect()
    con.execute("CREATE TABLE IF NOT EXISTS addresses (asset_id INTEGER PRIMARY KEY, text TEXT NOT NULL,"
                " name TEXT, city TEXT, ts INTEGER NOT NULL)")
    con.commit()


def address_of(asset_id: int) -> dict | None:
    r = db.connect().execute("SELECT text, name, city FROM addresses WHERE asset_id=?", (asset_id,)).fetchone()
    return {"text": r["text"], "name": r["name"], "city": r["city"]} if r else None


def _format_address(res: dict) -> tuple[str, str | None, str | None]:
    a = res.get("address") or {}
    street = next((a[k] for k in ("road", "pedestrian", "square", "footway", "path", "cycleway", "place",
                                  "hamlet", "neighbourhood") if a.get(k)), None)
    line1 = " ".join(x for x in (street, a.get("house_number")) if x)
    town = next((a[k] for k in ("city", "town", "village", "municipality", "county") if a.get(k)), None)
    line2 = " ".join(x for x in (a.get("postcode"), town) if x)
    text = ", ".join(x for x in (line1, line2) if x) or res.get("display_name", "")
    name = res.get("name") or None  # es. "Stazione Termini", "Bar Mario": il luogo esatto, se ha un nome
    if name and (street and name.lower() == street.lower() or a.get("house_number") and name == a.get("house_number")):
        name = None
    return text, name, town


def lookup_address(asset_id: int, lat: float, lon: float) -> dict:
    cached = address_of(asset_id)
    if cached:
        return cached
    with _lock:
        wait = 1.05 - (time.time() - _last_call[0])
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()
    params = {"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "format": "jsonv2", "zoom": "18", "addressdetails": "1",
              "accept-language": i18n.lang()}
    res = _get("https://nominatim.openstreetmap.org/reverse?" + urllib.parse.urlencode(params))
    if not isinstance(res, dict) or res.get("error"):
        raise RuntimeError(i18n.t("OpenStreetMap non conosce un indirizzo in questo punto"))
    text, name, city = _format_address(res)
    con = db.connect()
    con.execute("INSERT OR REPLACE INTO addresses(asset_id, text, name, city, ts) VALUES(?,?,?,?,?)",
                (asset_id, text, name, city, int(time.time())))
    con.commit()
    return {"text": text, "name": name, "city": city}
