"""Reverse geocoding offline con i dati GeoNames (cities500): coordinate -> città, regione, paese.

I nomi salvati nel database sono nella lingua dell'app: GeoNames li ha in inglese, le tabelle qui sotto danno quelli
italiani. Se la lingua cambia, relabel() rinomina i luoghi già salvati, senza ricalcolare nulla.
"""
from __future__ import annotations

import zipfile

import numpy as np

from . import config, db, i18n

# Nomi italiani per le città che GeoNames riporta in inglese.
CITY_IT = {
    "Rome": "Roma", "Milan": "Milano", "Florence": "Firenze", "Venice": "Venezia", "Naples": "Napoli",
    "Turin": "Torino", "Genoa": "Genova", "Padua": "Padova", "Mantua": "Mantova", "Syracuse": "Siracusa",
    "London": "Londra", "Paris": "Parigi", "Munich": "Monaco di Baviera", "Prague": "Praga",
    "Barcelona": "Barcellona", "Lisbon": "Lisbona", "Athens": "Atene", "Brussels": "Bruxelles",
    "Copenhagen": "Copenaghen", "Stockholm": "Stoccolma", "Berlin": "Berlino", "Hamburg": "Amburgo",
    "Cologne": "Colonia", "Frankfurt am Main": "Francoforte", "Zurich": "Zurigo", "Geneva": "Ginevra",
    "Nice": "Nizza", "Marseille": "Marsiglia", "Lyon": "Lione", "Warsaw": "Varsavia", "Krakow": "Cracovia",
    "Kraków": "Cracovia", "Ljubljana": "Lubiana", "Zagreb": "Zagabria", "Seville": "Siviglia",
    "Edinburgh": "Edimburgo", "Dublin": "Dublino", "Belgrade": "Belgrado", "Bucharest": "Bucarest",
    "Moscow": "Mosca", "Istanbul": "Istanbul", "Nuremberg": "Norimberga", "Dresden": "Dresda",
    "Stuttgart": "Stoccarda", "Strasbourg": "Strasburgo", "Antwerp": "Anversa", "The Hague": "L'Aia",
    "Basel": "Basilea", "Bern": "Berna", "Lucerne": "Lucerna", "Porto": "Porto", "Salzburg": "Salisburgo",
    "Split": "Spalato", "Dubrovnik": "Dubrovnik", "Rijeka": "Fiume", "Pula": "Pola", "Koper": "Capodistria",
    "New York City": "New York", "Tokyo": "Tokyo", "Beijing": "Pechino", "Cairo": "Il Cairo",
    "Jerusalem": "Gerusalemme", "Valletta": "La Valletta", "Luxembourg": "Lussemburgo", "Monaco": "Monaco",
    "Thessaloniki": "Salonicco", "Sofia": "Sofia", "Tirana": "Tirana", "Gdańsk": "Danzica", "Wrocław": "Breslavia",
    "Bratislava": "Bratislava", "Mainz": "Magonza", "Aachen": "Aquisgrana", "Regensburg": "Ratisbona",
    "Toulouse": "Tolosa", "Bordeaux": "Bordeaux", "Avignon": "Avignone", "Granada": "Granada",
    "Córdoba": "Cordova", "Zaragoza": "Saragozza", "Cádiz": "Cadice", "Corfu": "Corfù",
}
COUNTRY_IT = {
    "IT": "Italia", "FR": "Francia", "ES": "Spagna", "DE": "Germania", "AT": "Austria", "CH": "Svizzera",
    "GB": "Regno Unito", "IE": "Irlanda", "PT": "Portogallo", "NL": "Paesi Bassi", "BE": "Belgio",
    "LU": "Lussemburgo", "DK": "Danimarca", "SE": "Svezia", "NO": "Norvegia", "FI": "Finlandia",
    "IS": "Islanda", "PL": "Polonia", "CZ": "Repubblica Ceca", "SK": "Slovacchia", "HU": "Ungheria",
    "SI": "Slovenia", "HR": "Croazia", "BA": "Bosnia ed Erzegovina", "RS": "Serbia", "ME": "Montenegro",
    "AL": "Albania", "MK": "Macedonia del Nord", "GR": "Grecia", "BG": "Bulgaria", "RO": "Romania",
    "TR": "Turchia", "CY": "Cipro", "MT": "Malta", "VA": "Città del Vaticano", "SM": "San Marino",
    "MC": "Monaco", "AD": "Andorra", "LI": "Liechtenstein", "EE": "Estonia", "LV": "Lettonia",
    "LT": "Lituania", "UA": "Ucraina", "MD": "Moldavia", "BY": "Bielorussia", "RU": "Russia",
    "XK": "Kosovo", "US": "Stati Uniti", "CA": "Canada", "MX": "Messico", "BR": "Brasile",
    "AR": "Argentina", "CL": "Cile", "PE": "Perù", "CO": "Colombia", "CU": "Cuba", "MA": "Marocco",
    "TN": "Tunisia", "EG": "Egitto", "DZ": "Algeria", "ZA": "Sudafrica", "KE": "Kenya", "TZ": "Tanzania",
    "IL": "Israele", "JO": "Giordania", "AE": "Emirati Arabi Uniti", "SA": "Arabia Saudita", "QA": "Qatar",
    "IN": "India", "CN": "Cina", "JP": "Giappone", "KR": "Corea del Sud", "TH": "Thailandia",
    "VN": "Vietnam", "ID": "Indonesia", "MY": "Malesia", "SG": "Singapore", "PH": "Filippine",
    "AU": "Australia", "NZ": "Nuova Zelanda", "MV": "Maldive", "LK": "Sri Lanka", "NP": "Nepal",
    "GE": "Georgia", "AM": "Armenia", "IR": "Iran", "DO": "Repubblica Dominicana",
}
ADMIN_IT = {
    "Latium": "Lazio", "Lombardy": "Lombardia", "Tuscany": "Toscana", "Piedmont": "Piemonte",
    "Sicily": "Sicilia", "Sardinia": "Sardegna", "Apulia": "Puglia", "The Marches": "Marche",
    "Aosta Valley": "Valle d'Aosta", "Trentino-Alto Adige": "Trentino-Alto Adige",
    "Friuli Venezia Giulia": "Friuli-Venezia Giulia", "Bavaria": "Baviera", "Catalonia": "Catalogna",
    "Andalusia": "Andalusia", "Valencia": "Comunità Valenciana", "England": "Inghilterra",
    "Scotland": "Scozia", "Wales": "Galles", "Lisbon": "Lisbona", "Attica": "Attica",
}

_CACHE = config.GEO_DIR / "cities.npz"
_FORMAT = 2   # i nomi sono quelli di GeoNames; nella versione precedente erano già in italiano
_data: dict | None = None


def _build() -> None:
    src = config.GEO_DIR / "cities500.txt"
    if not src.exists():
        z = config.GEO_DIR / "cities500.zip"
        if not z.exists():
            raise RuntimeError(i18n.t("Dati GeoNames mancanti: esegui `python -m lollos setup`"))
        with zipfile.ZipFile(z) as zf:
            zf.extract("cities500.txt", config.GEO_DIR)
    admin = {}
    for line in (config.GEO_DIR / "admin1CodesASCII.txt").read_text("utf-8").splitlines():
        p = line.split("\t")
        if len(p) >= 2:
            admin[p[0]] = p[1]
    country = {}
    for line in (config.GEO_DIR / "countryInfo.txt").read_text("utf-8").splitlines():
        if line and not line.startswith("#"):
            p = line.split("\t")
            country[p[0]] = p[4]
    names, admins, countries, ccs, lat, lon, pop, tz = [], [], [], [], [], [], [], []
    with open(src, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if p[7] in ("PPLX", "PPLH", "PPLQ", "PPLW"):  # quartieri e luoghi storici/abbandonati
                continue
            names.append(p[1])
            admins.append(admin.get(f"{p[8]}.{p[10]}", ""))
            countries.append(country.get(p[8], p[8]))
            ccs.append(p[8])
            lat.append(float(p[4]))
            lon.append(float(p[5]))
            pop.append(int(p[14] or 0))
            tz.append(p[17] if len(p) > 17 else "")
    np.savez_compressed(
        _CACHE, name=np.array(names), admin=np.array(admins), country=np.array(countries), cc=np.array(ccs),
        lat=np.array(lat, dtype=np.float32), lon=np.array(lon, dtype=np.float32), pop=np.array(pop, dtype=np.int64),
        tz=np.array(tz), format=np.array(_FORMAT))


def _load() -> dict:
    global _data
    if _data is None:
        if not _CACHE.exists():
            _build()
        z = np.load(_CACHE)
        if "format" not in z.files:   # cache di una versione precedente
            z.close()
            _build()
            z = np.load(_CACHE)
        d = {k: z[k] for k in z.files if k != "format"}
        la, lo = np.radians(d["lat"]), np.radians(d["lon"])
        d["xyz"] = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=1).astype(np.float32)
        # raggio stimato dell'abitato in km (densità ~5000 ab/km²): Roma ~12 km, un paese ~1 km
        d["radius"] = np.maximum(1.0, np.sqrt(d["pop"] / (np.pi * 5000.0))).astype(np.float32)
        _data = d
    return _data


def _named(lang: str, city: str, admin: str, country: str, cc: str) -> tuple[str, str, str, str]:
    if lang == "it":
        return CITY_IT.get(city, city), ADMIN_IT.get(admin, admin), COUNTRY_IT.get(cc, country), cc
    return city, admin, country, cc


# nomi equivalenti nelle due lingue, per la ricerca: "rome" trova Roma e "roma" trova Rome
_PAIRS = [*CITY_IT.items(), *ADMIN_IT.items()]


def other_names(name: str) -> list[str]:
    return [b if name == a else a for a, b in _PAIRS if name in (a, b) and a != b]


def relabel() -> int:
    """Se la lingua dell'app è cambiata, rinomina città, regioni e paesi già salvati nel database."""
    want, con = i18n.lang(), db.connect()
    had = db.kv_get("places_lang", "it")
    if had == want:
        return 0
    saved = {tuple(r) for r in con.execute(
        "SELECT DISTINCT city, admin, country, cc FROM assets WHERE city IS NOT NULL")}
    if saved:
        d = _load()
        near = np.flatnonzero(np.isin(d["cc"], sorted({r[3] or "" for r in saved})))
        new = {}
        for raw in {tuple(str(d[k][i]) for k in ("name", "admin", "country", "cc")) for i in near}:
            if _named(had, *raw) in saved:
                new[_named(had, *raw)] = _named(want, *raw)
        con.executemany("UPDATE assets SET city=?, admin=?, country=? WHERE city=? AND admin=? AND country=? AND cc=?",
                        [(*b[:3], *a) for a, b in new.items()])
        con.commit()
    db.kv_set("places_lang", want)
    return len(saved)


def lookup(lat: np.ndarray, lon: np.ndarray, k: int = 120) -> list[tuple[str, str, str, str]]:
    """(città, regione, paese, codice paese) per ogni punto.

    Non il luogo più vicino in assoluto: tra i k più vicini vince quello dal cui abitato
    (un disco di raggio stimato dalla popolazione) il punto dista meno; a parità, il più
    popoloso. Così una foto a Prati o in periferia resta "Roma" e non diventa il nome
    della frazione o "Città del Vaticano".
    """
    d = _load()
    la, lo = np.radians(np.asarray(lat, dtype=np.float64)), np.radians(np.asarray(lon, dtype=np.float64))
    q = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=1).astype(np.float32)
    out = []
    for s in range(0, len(q), 64):
        dots = q[s:s + 64] @ d["xyz"].T
        idx = np.argpartition(-dots, k, axis=1)[:, :k]
        cand = np.take_along_axis(dots, idx, axis=1)
        km = np.arccos(np.clip(cand, -1, 1)) * 6371.0
        outside = np.maximum(0.0, km - d["radius"][idx])
        score = outside - 1e-9 * d["pop"][idx]  # a parità (dentro più abitati) vince il più grande
        best = idx[np.arange(len(idx)), np.argmin(score, axis=1)]
        for b in best:
            out.append(_named(i18n.lang(), *(str(d[k][b]) for k in ("name", "admin", "country", "cc"))))
    return out


def timezone_at(lat: float, lon: float) -> str | None:
    """Fuso orario (nome IANA, es. "Europe/Lisbon") del luogo abitato più vicino. Tutto offline.

    Vicino a un confine può prendere il fuso del paese accanto: va bene per correggere l'ora di una foto
    di qualche ora, non per un orologio. None se i dati dei luoghi non ci sono."""
    try:
        d = _load()
    except Exception:  # noqa: BLE001
        return None
    la, lo = np.radians(lat), np.radians(lon)
    q = np.array([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], dtype=np.float32)
    return str(d["tz"][int(np.argmax(d["xyz"] @ q))]) or None


def geocode_pending() -> int:
    con = db.connect()
    rows = con.execute("SELECT id, lat, lon FROM assets WHERE geo_done=0 AND meta_done=1 AND lat IS NOT NULL").fetchall()
    if rows:
        places = lookup(np.array([r["lat"] for r in rows]), np.array([r["lon"] for r in rows]))
        con.executemany("UPDATE assets SET city=?, admin=?, country=?, cc=?, geo_done=1 WHERE id=?",
                        [(*p, r["id"]) for p, r in zip(places, rows)])
    con.execute("UPDATE assets SET geo_done=1 WHERE geo_done=0 AND meta_done=1 AND lat IS NULL")
    con.commit()
    return len(rows)
