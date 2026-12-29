"""Date scritte nella ricerca: "27 marzo 2025", "27/3/25", "2025-03-27", "marzo 2024", "estate 2023",
"natale", "dal 3 al 10 agosto", "ieri", "mese scorso"…

Ogni data trovata diventa un intervallo di giorni (inizio e fine compresi), eventualmente "ogni anno"
quando l'anno non è indicato ("27 marzo", "natale", "estate"). Il testo riconosciuto viene tolto dalla
ricerca, così non finisce cercato come contenuto o come testo scritto.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
import unicodedata

MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
          "ottobre", "novembre", "dicembre"]
MONTH_WORDS = {m: i + 1 for i, m in enumerate(MONTHS)}
MONTH_WORDS.update({m[:3]: i + 1 for i, m in enumerate(MONTHS)})
MONTH_WORDS.update({"sett": 9, "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
                    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12})
MONTH_WORDS.pop("mag", None)  # "mag" è anche un'abbreviazione comune di altro; "maggio" resta
MONTH_WORDS["mag"] = 5

_M = "|".join(sorted(MONTH_WORDS, key=len, reverse=True))
_Y = r"(?:19[89]\d|20\d\d)"


def _strip(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _last_day(y: int, m: int) -> int:
    return calendar.monthrange(y, m)[1]


def _easter(y: int) -> dt.date:
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return dt.date(y, month, day)


def _fmt(d: dt.date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


STREETS = {"via", "viale", "piazza", "piazzale", "corso", "largo", "vicolo", "lungotevere", "ponte", "stazione",
           "rue", "strasse", "avenue"}


class Span:
    """Intervallo di date. Con every_year=True vale per mese e giorno di qualsiasi anno."""

    def __init__(self, start: tuple[int | None, int, int], end: tuple[int | None, int, int], label: str,
                 every_year: bool = False) -> None:
        self.start, self.end, self.label, self.every_year = start, end, label, every_year

    def sql(self, col: str = "a.taken_at") -> tuple[str, list]:
        if self.every_year:
            a = f"{self.start[1]:02d}-{self.start[2]:02d}"
            b = f"{self.end[1]:02d}-{self.end[2]:02d}"
            md = f"substr({col}, 6, 5)"
            if a <= b:
                return f"({md} BETWEEN ? AND ?)", [a, b]
            return f"({md} >= ? OR {md} <= ?)", [a, b]  # a cavallo di capodanno (inverno, 30 dic - 2 gen)
        a = f"{self.start[0]:04d}-{self.start[1]:02d}-{self.start[2]:02d}"
        b = f"{self.end[0]:04d}-{self.end[1]:02d}-{self.end[2]:02d}"
        return f"(substr({col}, 1, 10) BETWEEN ? AND ?)", [a, b]

    def as_filter(self) -> dict:
        return {"type": "date", "label": self.label, "value": [self.start, self.end, self.every_year]}


def _day(y: int | None, m: int, d: int, label: str) -> Span | None:
    try:
        dt.date(y or 2000, m, d)
    except ValueError:
        return None
    return Span((y, m, d), (y, m, d), label, every_year=y is None)


def _month(y: int | None, m: int, label: str) -> Span:
    return Span((y, m, 1), (y, m, _last_day(y or 2001, m) if y or m != 2 else 29), label, every_year=y is None)


def _year(y: int) -> Span:
    return Span((y, 1, 1), (y, 12, 31), str(y))


def _y2(s: str | None) -> int | None:
    s = (s or "").lstrip("'")
    if not s:
        return None
    y = int(s)
    return y + 2000 if y < 100 and y <= dt.date.today().year % 100 + 1 else y + 1900 if y < 100 else y


SEASONS = {  # (mese, giorno) di inizio e fine
    "primavera": ((3, 21), (6, 20)), "estate": ((6, 21), (9, 22)), "autunno": ((9, 23), (12, 20)),
    "inverno": ((12, 21), (3, 20)),
}
FIXED = {  # feste a data fissa: (mese, giorno) di inizio e fine
    "natale": ((12, 24), (12, 26)), "vigilia di natale": ((12, 24), (12, 24)), "santo stefano": ((12, 26), (12, 26)),
    "capodanno": ((12, 31), (1, 1)), "ferragosto": ((8, 15), (8, 15)), "san valentino": ((2, 14), (2, 14)),
    "halloween": ((10, 31), (10, 31)), "epifania": ((1, 6), (1, 6)), "befana": ((1, 6), (1, 6)),
    "festa della repubblica": ((6, 2), (6, 2)), "festa della liberazione": ((4, 25), (4, 25)),
    "25 aprile": ((4, 25), (4, 25)), "primo maggio": ((5, 1), (5, 1)), "ognissanti": ((11, 1), (11, 1)),
    "vacanze di natale": ((12, 22), (1, 7)),
}


def _span_md(name: str, y: int | None, a: tuple[int, int], b: tuple[int, int]) -> Span:
    label = f"{name.capitalize()} {y}" if y else name.capitalize()
    if y is None:
        return Span((None, *a), (None, *b), label, every_year=True)
    if a <= b:
        return Span((y, *a), (y, *b), label)
    # a cavallo d'anno: "inverno 2024" va da dicembre 2024 a marzo 2025; "capodanno 2025" è la notte 31/12/2024
    if name == "capodanno":
        return Span((y - 1, *a), (y, *b), label)
    return Span((y, *a), (y + 1, *b), label)


def parse(q: str, today: dt.date | None = None) -> tuple[list[Span], str]:
    """Date trovate nel testo e testo rimanente."""
    today = today or dt.date.today()
    s = " " + _strip(q) + " "
    found: list[Span] = []

    def take(pattern: str, make) -> None:
        nonlocal s
        while True:
            m = re.search(pattern, s)
            if not m:
                return
            before = s[:m.start()].split()
            span = None if before and before[-1] in STREETS else make(m)  # "via 20 settembre" è un indirizzo
            if span is None:
                # non è una data: resta nel testo, segnato perché nessuna espressione lo ritrovi (sarebbe un ciclo senza fine)
                s = s[:m.start()] + " \x00" + m.group(0).strip().replace(" ", "\x00") + " " + s[m.end():]
                continue
            found.append(span)
            s = s[:m.start()] + " " + s[m.end():]

    def month_of(w: str) -> int:
        return MONTH_WORDS[w.rstrip(".")]

    # intervalli: "dal 3 al 10 agosto 2025", "dal 28 luglio al 3 agosto 2024", "da marzo a maggio 2024"
    def rng(m):
        d1, m1, d2, m2, y = m.group(1), m.group(2), m.group(3), m.group(4), _y2(m.group(5))
        mo2 = month_of(m2)
        mo1 = month_of(m1) if m1 else mo2
        try:
            if y is None:
                a, b = (mo1, int(d1)), (mo2, int(d2))
                dt.date(2000, *a), dt.date(2000, *b)
                return Span((None, *a), (None, *b), m.group(0).strip(), every_year=True)
            y1 = y - 1 if (mo1, int(d1)) > (mo2, int(d2)) else y
            dt.date(y1, mo1, int(d1)), dt.date(y, mo2, int(d2))
            return Span((y1, mo1, int(d1)), (y, mo2, int(d2)), m.group(0).strip())
        except ValueError:
            return None
    take(rf" dal?l?'? ?(\d{{1,2}})(?: ({_M})\.?)? (?:al|a|fino al) (\d{{1,2}}) ({_M})\.?(?: ({_Y}|'?\d\d))?(?= )", rng)

    def mrng(m):
        a, b, y = month_of(m.group(1)), month_of(m.group(2)), _y2(m.group(3))
        if y is None:
            return Span((None, a, 1), (None, b, _last_day(2001, b) if b != 2 else 29), m.group(0).strip(), every_year=True)
        y1 = y - 1 if a > b else y
        return Span((y1, a, 1), (y, b, _last_day(y, b)), m.group(0).strip())
    take(rf" da ({_M}) a ({_M})(?: ({_Y}))?(?= )", mrng)

    # numeriche: 2025-03-27, 27/3/2025, 27-03-25, 27.3.2025, 27/3
    take(r" (\d{4})-(\d{1,2})-(\d{1,2})(?= )",
         lambda m: _day(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(0).strip()))
    take(r" (\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})(?= )",
         lambda m: _day(_y2(m.group(3)), int(m.group(2)), int(m.group(1)), m.group(0).strip()))
    take(r" (\d{1,2})/(\d{1,2})(?= )", lambda m: _day(None, int(m.group(2)), int(m.group(1)), m.group(0).strip()))
    # "anni 2010", "anni '90"
    def decade(m):
        y = int(m.group(1))
        y = y if y > 100 else (1900 + y if y >= 50 else 2000 + y)
        return Span((y, 1, 1), (y + 9, 12, 31), f"Anni {y}")
    take(r" anni '?(\d0|\d{3}0)(?= )", decade)

    # feste e stagioni, con o senza anno
    for name, (a, b) in sorted(FIXED.items(), key=lambda kv: -len(kv[0])):
        take(rf" {name}(?: (?:del |nel )?({_Y}))?(?= )", lambda m, n=name, a=a, b=b: _span_md(n, _y2(m.group(1)), a, b))
    take(rf" pasqua(?: (?:del |nel )?({_Y}))?(?= )", lambda m: (lambda y: Span(
        (y, *(_easter(y).month, _easter(y).day)), (y, *((_easter(y) + dt.timedelta(1)).month, (_easter(y) + dt.timedelta(1)).day)),
        f"Pasqua {y}"))(_y2(m.group(1)) or today.year) if m.group(1) else None)
    for name, (a, b) in SEASONS.items():
        take(rf" (?:in |d')?{name}(?: (?:del |nel )?({_Y}))?(?= )", lambda m, n=name, a=a, b=b: _span_md(n, _y2(m.group(1)), a, b))

    # giorno e mese a parole: "27 marzo 2025", "1° maggio", "27 marzo", "primo agosto 2024"
    def dmy(m):
        d = 1 if m.group(1) in ("primo", "1o") else int(m.group(1).rstrip("°o"))
        return _day(_y2(m.group(3)), month_of(m.group(2)), d, m.group(0).strip())
    take(rf" (\d{{1,2}}°?|primo|1o) ({_M})\.?(?: (?:del |nel )?({_Y}|'\d\d))?(?= )", dmy)
    # mese (con o senza anno): "marzo 2025", "marzo del 2024", "a marzo"
    take(rf" ({_M})(?: (?:del |nel )?({_Y}|'\d\d))?(?= )",
         lambda m: _month(_y2(m.group(2)), month_of(m.group(1)), m.group(0).strip()) if len(m.group(1)) >= 4 or m.group(2) else None)
    # anno da solo
    take(rf" (?:nel |del )?({_Y})(?= )", lambda m: _year(int(m.group(1))))

    # espressioni relative a oggi
    rel = {
        "oggi": (today, today), "ieri": (today - dt.timedelta(1), today - dt.timedelta(1)),
        "l'altro ieri": (today - dt.timedelta(2), today - dt.timedelta(2)),
        "altro ieri": (today - dt.timedelta(2), today - dt.timedelta(2)),
        "questa settimana": (today - dt.timedelta(today.weekday()), today),
        "settimana scorsa": (today - dt.timedelta(today.weekday() + 7), today - dt.timedelta(today.weekday() + 1)),
        "questo mese": (today.replace(day=1), today),
        "mese scorso": ((today.replace(day=1) - dt.timedelta(1)).replace(day=1), today.replace(day=1) - dt.timedelta(1)),
        "quest'anno": (dt.date(today.year, 1, 1), today), "questo anno": (dt.date(today.year, 1, 1), today),
        "anno scorso": (dt.date(today.year - 1, 1, 1), dt.date(today.year - 1, 12, 31)),
        "l'anno scorso": (dt.date(today.year - 1, 1, 1), dt.date(today.year - 1, 12, 31)),
        "ultimo mese": (today - dt.timedelta(30), today), "ultima settimana": (today - dt.timedelta(7), today),
    }
    for word, (a, b) in sorted(rel.items(), key=lambda kv: -len(kv[0])):
        take(rf" (?:la |il |l')?{re.escape(word)}(?= )", lambda m, a=a, b=b, w=word: Span(
            (a.year, a.month, a.day), (b.year, b.month, b.day), w.capitalize() if a == b else f"{w.capitalize()} ({_fmt(a)} – {_fmt(b)})"))

    rest = " ".join(s.replace("\x00", " ").split())
    for sp in found:  # etichette leggibili
        if not sp.every_year and sp.start == sp.end:
            sp.label = _fmt(dt.date(*sp.start))
        sp.label = sp.label[:1].upper() + sp.label[1:]
    return found, rest
