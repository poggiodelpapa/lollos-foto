"""Punti d'interesse e quartieri vicini alle foto (stazioni, monumenti, piazze, monti, laghi…).

Dati GeoNames per paese, scaricati una volta sul Mac. Si tengono solo i luoghi che hanno
almeno una foto nelle vicinanze: così "Tiburtina" o "Navona" diventano ricerche per luogo.
"""
from __future__ import annotations

import io
import re
import unicodedata
import urllib.request
import zipfile

import numpy as np

from . import config, db, i18n

COUNTRY_DIR = config.GEO_DIR / "paesi"

# codice GeoNames -> (tipo, raggio in km entro cui una foto "è lì"). Il tipo è salvato così nel database;
# all'interfaccia arriva tradotto (kind_label)
KINDS: dict[str, tuple[str, float]] = {
    "PPLX": ("quartiere", 1.1), "ADM5": ("quartiere", 1.2),
    "RSTN": ("stazione", 0.45), "MTRO": ("metro", 0.3), "STNB": ("stazione", 0.3), "AIRP": ("aeroporto", 1.5),
    "CH": ("chiesa", 0.2), "MSTY": ("monastero", 0.3), "MSQE": ("moschea", 0.2), "SYG": ("sinagoga", 0.2),
    "TMPL": ("tempio", 0.25), "SHRN": ("santuario", 0.3), "MUS": ("museo", 0.25), "MNMT": ("monumento", 0.2),
    "ANS": ("sito antico", 0.3), "AMTH": ("anfiteatro", 0.3), "ARCH": ("arco", 0.15), "RUIN": ("rovine", 0.25),
    "HSTS": ("sito storico", 0.25), "PAL": ("palazzo", 0.25), "CSTL": ("castello", 0.4), "FT": ("forte", 0.4),
    "TOWR": ("torre", 0.2), "SQR": ("piazza", 0.2), "BDG": ("ponte", 0.25), "STDM": ("stadio", 0.5),
    "THTR": ("teatro", 0.2), "GDN": ("giardino", 0.4), "ZOO": ("zoo", 0.6), "UNIV": ("università", 0.4),
    "SCH": ("scuola", 0.2), "LIBR": ("biblioteca", 0.2), "TMB": ("mausoleo", 0.2), "GATE": ("porta", 0.15),
    "PYR": ("piramide", 0.2), "OBS": ("osservatorio", 0.3), "PIER": ("molo", 0.3), "LTHSE": ("faro", 0.3),
    "MALL": ("centro commerciale", 0.3), "MKT": ("mercato", 0.25), "CMTY": ("cimitero", 0.4),
    "AQC": ("acquedotto", 0.4), "CAVE": ("grotta", 0.4), "PRK": ("parco", 0.5), "PRT": ("porto", 0.6),
    "AMUS": ("parco divertimenti", 0.8), "MT": ("monte", 2.0), "MTS": ("monti", 3.0), "PK": ("cima", 1.5),
    "HLL": ("colle", 0.4), "ISL": ("isola", 0.5), "BCH": ("spiaggia", 0.7), "CAPE": ("capo", 1.0),
    "PASS": ("passo", 1.0), "VLC": ("vulcano", 3.0), "LK": ("lago", 2.5), "BAY": ("baia", 1.5),
    "COVE": ("cala", 0.6), "FLLS": ("cascata", 0.5), "HBR": ("porto", 0.6), "GLCR": ("ghiacciaio", 2.0),
}
_PLACE_CODES = {"PPL", "PPLA", "PPLA2", "PPLA3", "PPLA4", "PPLC", "PPLL", "PPLF", "PPLS"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _download(cc: str) -> bool:
    COUNTRY_DIR.mkdir(parents=True, exist_ok=True)
    dest = COUNTRY_DIR / f"{cc}.zip"
    if dest.exists():
        return True
    try:
        req = urllib.request.Request(f"https://download.geonames.org/export/dump/{cc}.zip",
                                     headers={"User-Agent": "lollos-foto"})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        zipfile.ZipFile(io.BytesIO(data)).namelist()  # verifica che sia uno zip valido
        tmp = dest.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(dest)
        return True
    except Exception as e:  # noqa: BLE001  (senza internet si riprova al prossimo aggiornamento)
        print(i18n.t("Dati dei luoghi per {cc} non scaricati: {error}", cc=cc, error=e))
        return False


def _km(lat1, lon1, lat2, lon2):
    """Distanza in km (approssimazione piana, più che sufficiente sotto i 10 km)."""
    x = np.radians(lon2 - lon1) * np.cos(np.radians((lat1 + lat2) / 2))
    y = np.radians(lat2 - lat1)
    return 6371.0 * np.sqrt(x * x + y * y)


def photo_points() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rows = db.connect().execute(
        f"SELECT id, lat, lon FROM assets WHERE {db.VISIBLE} AND stack_primary=1 AND lat IS NOT NULL").fetchall()
    return (np.array([r["id"] for r in rows], dtype=np.int64), np.array([r["lat"] for r in rows]),
            np.array([r["lon"] for r in rows]))


def ensure_table() -> None:
    con = db.connect()
    con.execute(
        "CREATE TABLE IF NOT EXISTS pois (id INTEGER PRIMARY KEY, name TEXT NOT NULL, names TEXT NOT NULL,"
        " code TEXT NOT NULL, kind TEXT NOT NULL, lat REAL NOT NULL, lon REAL NOT NULL, radius REAL NOT NULL,"
        " cc TEXT, count INTEGER NOT NULL)")
    con.commit()


DISTRICT_CODES = {"PPLX", "ADM5"}   # quartieri, rioni, zone di una città
DISTRICT_MAX_KM = 1.6


def assign_districts(force: bool = False) -> dict:
    """Quartiere di ogni foto con coordinate: il più vicino tra quelli noti a GeoNames, entro 1,6 km.

    Vale per tutte le città (Roma, Parigi, Berlino…), senza elenchi scritti a mano. I dati sono quelli già
    scaricati per paese; non si manda nessuna coordinata fuori dal Mac.
    """
    con = db.connect()
    rows = con.execute(f"SELECT id, lat, lon, cc, city FROM assets WHERE {db.VISIBLE} AND lat IS NOT NULL AND cc IS NOT NULL").fetchall()
    sig = f"{len(rows)}:{round(sum(r['lat'] + r['lon'] for r in rows), 3)}:v1"
    if not force and db.kv_get("districts_sig") == sig:
        return {"rebuilt": False}
    by_cc: dict[str, list] = {}
    for r in rows:
        by_cc.setdefault(r["cc"], []).append(r)
    updates = []
    for cc, items in by_cc.items():
        path = COUNTRY_DIR / f"{cc}.zip"
        if not path.exists() and not _download(cc):
            continue
        plat = np.array([r["lat"] for r in items])
        plon = np.array([r["lon"] for r in items])
        CELL = 0.05
        cells = {(a + da, b + dbb) for a, b in zip(np.floor(plat / CELL).astype(int), np.floor(plon / CELL).astype(int))
                 for da in (-1, 0, 1) for dbb in (-1, 0, 1)}
        names, la, lo = [], [], []
        with zipfile.ZipFile(path) as zf, zf.open(f"{cc}.txt") as f:
            for raw in io.TextIOWrapper(f, encoding="utf-8"):
                p = raw.split("\t", 9)
                if p[7] not in DISTRICT_CODES:
                    continue
                y, x = float(p[4]), float(p[5])
                if (int(y // CELL), int(x // CELL)) in cells:
                    names.append(p[1]); la.append(y); lo.append(x)
        if not names:
            continue
        la, lo = np.array(la), np.array(lo)
        for s in range(0, len(items), 1000):
            d = _km(plat[s:s + 1000, None], plon[s:s + 1000, None], la[None, :], lo[None, :])
            best = d.argmin(1)
            for k, (j, r) in enumerate(zip(best, items[s:s + 1000])):
                name = names[j]
                city = r["city"] or ""
                # "Paris 04", "Wien 01": numeri di circoscrizione che non dicono nulla in più della città
                if d[k, j] > DISTRICT_MAX_KM or norm(name) == norm(city) or (city and norm(name).startswith(norm(city)) and any(c.isdigit() for c in name)):
                    continue
                updates.append((name, r["id"]))
    con.execute("UPDATE assets SET district=NULL")
    con.executemany("UPDATE assets SET district=? WHERE id=?", updates)
    con.commit()
    db.kv_set("districts_sig", sig)
    return {"rebuilt": True, "with_district": len(updates)}


def build(force: bool = False) -> dict:
    """Ricostruisce l'elenco dei luoghi vicini alle foto. Veloce; rifatto solo se le foto con GPS cambiano."""
    ensure_table()
    con = db.connect()
    ids, plat, plon = photo_points()
    ccs = sorted({r["cc"] for r in con.execute(f"SELECT DISTINCT cc FROM assets WHERE {db.VISIBLE} AND cc IS NOT NULL")})
    have = [cc for cc in ccs if _download(cc)]
    sig = f"{len(ids)}:{','.join(have)}:{round(float(plat.sum() + plon.sum()), 3) if len(ids) else 0}"
    if not force and db.kv_get("gazetteer_sig") == sig:
        return {"pois": con.execute("SELECT COUNT(*) c FROM pois").fetchone()["c"], "rebuilt": False}
    out = []
    if len(ids):
        CELL = 0.04
        cells = set()
        for a, b in zip(np.floor(plat / CELL).astype(int), np.floor(plon / CELL).astype(int)):
            for da in (-1, 0, 1):
                for dbb in (-1, 0, 1):
                    cells.add((a + da, b + dbb))
        for cc in have:
            cand = []
            with zipfile.ZipFile(COUNTRY_DIR / f"{cc}.zip") as zf, zf.open(f"{cc}.txt") as f:
                for raw in io.TextIOWrapper(f, encoding="utf-8"):
                    p = raw.rstrip("\n").split("\t")
                    code = p[7]
                    if code in KINDS:
                        kind, radius = KINDS[code]
                    elif code in _PLACE_CODES:
                        pop = int(p[14] or 0)
                        kind, radius = "località", float(min(6.0, max(1.2, (pop / (np.pi * 5000.0)) ** 0.5)))
                    else:
                        continue
                    la, lo = float(p[4]), float(p[5])
                    if (int(la // CELL), int(lo // CELL)) not in cells:
                        continue
                    if "approximate location" in p[1].lower():
                        continue
                    cand.append((int(p[0]), p[1], p[3], code, kind, la, lo, radius))
            if not cand:
                continue
            cla, clo = np.array([c[5] for c in cand]), np.array([c[6] for c in cand])
            rad = np.array([c[7] for c in cand])
            counts = np.zeros(len(cand), dtype=np.int64)
            for s in range(0, len(cand), 2000):
                d = _km(cla[s:s + 2000, None], clo[s:s + 2000, None], plat[None, :], plon[None, :])
                counts[s:s + 2000] = (d <= rad[s:s + 2000, None]).sum(1)
            for c, n in zip(cand, counts):
                if n:
                    alts = [a for a in c[2].split(",") if a and all(ord(ch) < 0x250 for ch in a)]
                    names, seen = [], set()
                    for a in [c[1], *alts]:
                        k = norm(a)
                        if k and k not in seen and len("|".join(names)) < 500:
                            seen.add(k)
                            names.append(a)
                    out.append((c[0], c[1], "|".join(names), c[3], c[4], c[5], c[6], c[7], cc, int(n)))
    con.execute("DELETE FROM pois")
    con.executemany("INSERT OR REPLACE INTO pois VALUES (?,?,?,?,?,?,?,?,?,?)", out)
    con.commit()
    db.kv_set("gazetteer_sig", sig)
    _cache.clear()
    return {"pois": len(out), "rebuilt": True, "countries": have}


_cache: dict = {}


def _all() -> list[dict]:
    if "rows" not in _cache:
        ensure_table()
        rows = [dict(r) for r in db.connect().execute("SELECT * FROM pois")]
        for r in rows:
            r["kind_label"] = i18n.t(r["kind"])
            r["alts"] = r["names"].split("|")
            r["norms"] = [norm(a) for a in r["alts"]]
        _cache["rows"] = rows
    return _cache["rows"]


def invalidate() -> None:
    _cache.clear()


def find(tokens: list[str], limit: int = 6) -> list[dict]:
    """Luoghi il cui nome (o un nome alternativo) contiene tutte le parole date, come inizio di parola."""
    if not tokens:
        return []
    pats = [re.compile(r"(?:^| )" + re.escape(t)) for t in tokens]
    hits = []
    for r in _all():
        best = None
        for alt, n in zip(r["alts"], r["norms"]):
            if all(p.search(n) for p in pats):
                extra = len(n.split()) - len(tokens)  # meno parole in più = corrispondenza più precisa
                if best is None or extra < best[0]:
                    best = (extra, alt)
        if best:
            hits.append({**{k: r[k] for k in ("id", "name", "kind", "kind_label", "code", "lat", "lon", "radius", "cc", "count")},
                         "label": best[1], "extra": best[0]})
    # prima le corrispondenze esatte, poi i luoghi con più foto; i nomi doppi vicini si fondono
    hits.sort(key=lambda h: (h["extra"] > 0, -h["count"]))
    out: list[dict] = []
    for h in hits:
        if any(norm(o["label"]) == norm(h["label"]) and _km(o["lat"], o["lon"], h["lat"], h["lon"]) < 1.5 for o in out):
            continue
        out.append(h)
        if len(out) >= limit:
            break
    return out


def assets_near(lat: float, lon: float, radius: float) -> list[int]:
    ids, plat, plon = photo_points()
    if not len(ids):
        return []
    return [int(i) for i in ids[_km(lat, lon, plat, plon) <= radius]]


def assets_in_district(name: str, lat: float, lon: float, max_km: float = 4.0) -> list[int]:
    """Foto assegnate al quartiere con questo nome (quello vicino a lat/lon, non un omonimo altrove)."""
    rows = db.connect().execute(
        f"SELECT id, lat, lon FROM assets WHERE {db.VISIBLE} AND stack_primary=1 AND (district=? OR district LIKE ?)",
        (name, f"% {name}")).fetchall()   # "Trastevere" e "Rione Trastevere"
    return [r["id"] for r in rows if _km(lat, lon, r["lat"], r["lon"]) <= max_km]


def top(limit: int = 60) -> list[dict]:
    """I punti d'interesse più fotografati (esclusi quartieri e località, che hanno già le loro pagine)."""
    rows = [r for r in _all() if r["kind"] not in ("località", "quartiere")]
    rows.sort(key=lambda r: -r["count"])
    out: list[dict] = []
    for r in rows:
        if any(_km(o["lat"], o["lon"], r["lat"], r["lon"]) < 0.15 for o in out):
            continue  # stesso posto con un altro nome
        out.append({k: r[k] for k in ("id", "name", "kind_label", "lat", "lon", "radius", "cc", "count")})
        if len(out) >= limit:
            break
    return out


def get(poi_id: int) -> dict | None:
    return next((r for r in _all() if r["id"] == poi_id), None)
