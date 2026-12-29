"""Date scritte nella ricerca: "27 marzo 2025", "27/3/25", "2025-03-27", "marzo 2024", "estate 2023",
"natale", "dal 3 al 10 agosto", "ieri", "mese scorso"…

Ogni data trovata diventa un intervallo di giorni (inizio e fine compresi), eventualmente "ogni anno"
quando l'anno non è indicato ("27 marzo", "natale", "estate"). Il testo riconosciuto viene tolto dalla
ricerca, così non finisce cercato come contenuto o come testo scritto.

Le espressioni sono scritte a parte per ogni lingua (_italian, _english): vale quella dell'app.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
import unicodedata

from . import i18n

MONTHS = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
          "ottobre", "novembre", "dicembre"]
MONTH_WORDS = {m: i + 1 for i, m in enumerate(MONTHS)}
MONTH_WORDS.update({m[:3]: i + 1 for i, m in enumerate(MONTHS)})
MONTH_WORDS.update({"sett": 9, "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7,
                    "august": 8, "september": 9, "october": 10, "november": 11, "december": 12})
MONTH_WORDS.pop("mag", None)  # "mag" è anche un'abbreviazione comune di altro; "maggio" resta
MONTH_WORDS["mag"] = 5

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
MONTH_WORDS_EN = {w: i + 1 for i, m in enumerate(MONTHS_EN) for w in (m.lower(), m[:3].lower())} | {"sept": 9}
_ME = "|".join(sorted(MONTH_WORDS_EN, key=len, reverse=True))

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
    if i18n.lang() == "en":
        m = MONTHS_EN[d.month - 1]
        return f"{m} {d.day}, {d.year}" if i18n.month_first() else f"{d.day} {m} {d.year}"
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


STREETS = {"via", "viale", "piazza", "piazzale", "corso", "largo", "vicolo", "lungotevere", "ponte", "stazione",
           "rue", "strasse", "avenue", "street", "road", "square"}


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
    """Anno scritto con due o quattro cifre: "24", "'24", "2024"."""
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
SEASONS_EN = {"spring": SEASONS["primavera"], "summer": SEASONS["estate"], "autumn": SEASONS["autunno"],
              "fall": SEASONS["autunno"], "winter": SEASONS["inverno"]}
FIXED_EN = {
    "christmas": ((12, 24), (12, 26)), "christmas eve": ((12, 24), (12, 24)), "christmas day": ((12, 25), (12, 25)),
    "boxing day": ((12, 26), (12, 26)), "christmas holidays": ((12, 22), (1, 7)), "new year": ((12, 31), (1, 1)),
    "new year's eve": ((12, 31), (12, 31)), "new year's day": ((1, 1), (1, 1)), "halloween": ((10, 31), (10, 31)),
    "valentine's day": ((2, 14), (2, 14)), "st patrick's day": ((3, 17), (3, 17)), "epiphany": ((1, 6), (1, 6)),
    "may day": ((5, 1), (5, 1)), "all saints' day": ((11, 1), (11, 1)),
}


def _span_md(name: str, y: int | None, a: tuple[int, int], b: tuple[int, int]) -> Span:
    label = f"{name.capitalize()} {y}" if y else name.capitalize()
    if y is None:
        return Span((None, *a), (None, *b), label, every_year=True)
    if a <= b:
        return Span((y, *a), (y, *b), label)
    # a cavallo d'anno: "inverno 2024" va da dicembre 2024 a marzo 2025; "capodanno 2025" è la notte 31/12/2024
    if name in ("capodanno", "new year"):
        return Span((y - 1, *a), (y, *b), label)
    return Span((y, *a), (y + 1, *b), label)


class _Text:
    """Il testo cercato, da cui le espressioni trovate vengono tolte man mano."""

    def __init__(self, q: str) -> None:
        self.s = " " + " ".join(_strip(q).replace("\u2019", "'").split()) + " "
        self.found: list[Span] = []

    def take(self, pattern: str, make) -> None:
        while m := re.search(pattern, self.s):
            before = self.s[:m.start()].split()
            span = None if before and before[-1] in STREETS else make(m)  # "via 20 settembre" è un indirizzo
            if span is None:
                # non è una data: resta nel testo, segnato perché nessuna espressione lo ritrovi (sarebbe un ciclo senza fine)
                self.s = self.s[:m.start()] + " \x00" + m.group(0).strip().replace(" ", "\x00") + " " + self.s[m.end():]
                continue
            self.found.append(span)
            self.s = self.s[:m.start()] + " " + self.s[m.end():]

    def relative(self, words: dict[str, tuple[dt.date, dt.date]], article: str) -> None:
        """Espressioni relative a oggi: "ieri", "mese scorso"…"""
        for word, (a, b) in sorted(words.items(), key=lambda kv: -len(kv[0])):
            label = word.capitalize() if a == b else f"{word.capitalize()} ({_fmt(a)} – {_fmt(b)})"
            self.take(rf" (?:{article})?{re.escape(word)}(?= )", lambda m, a=a, b=b, label=label: Span(
                (a.year, a.month, a.day), (b.year, b.month, b.day), label))


def _range(a: tuple[int, int], b: tuple[int, int], y: int | None, label: str) -> Span | None:
    """Da (mese, giorno) a (mese, giorno); senza anno vale per tutti gli anni."""
    try:
        if y is None:
            dt.date(2000, *a), dt.date(2000, *b)
            return Span((None, *a), (None, *b), label, every_year=True)
        y1 = y - 1 if a > b else y
        dt.date(y1, *a), dt.date(y, *b)
        return Span((y1, *a), (y, *b), label)
    except ValueError:
        return None


def _months(a: int, b: int, y: int | None, label: str) -> Span:
    return _range((a, 1), (b, _last_day(y or 2001, b) if y or b != 2 else 29), y, label)


def _easter_span(y: int, label: str) -> Span:
    a, b = _easter(y), _easter(y) + dt.timedelta(1)
    return Span((y, a.month, a.day), (y, b.month, b.day), label)


def _decade(text: str, label: str) -> Span:
    y = int(text)
    y = y if y > 100 else (1900 + y if y >= 50 else 2000 + y)
    return Span((y, 1, 1), (y + 9, 12, 31), label.format(y))


def _last_season(name: str, today: dt.date, a: tuple[int, int], b: tuple[int, int]) -> Span:
    """L'ultima già finita: "estate scorsa", "last summer"."""
    ended = today.year if dt.date(today.year, *b) < today else today.year - 1
    return _span_md(name, ended - 1 if a > b else ended, a, b)


def parse(q: str, today: dt.date | None = None) -> tuple[list[Span], str]:
    """Date trovate nel testo e testo rimanente."""
    text = _Text(q)
    (_english if i18n.lang() == "en" else _italian)(text, today or dt.date.today())
    rest = " ".join(text.s.replace("\x00", " ").split())
    for sp in text.found:  # etichette leggibili
        if not sp.every_year and sp.start == sp.end:
            sp.label = _fmt(dt.date(*sp.start))
        sp.label = sp.label[:1].upper() + sp.label[1:]
    return text.found, rest


def _italian(text: _Text, today: dt.date) -> None:
    take = text.take

    def month_of(w: str) -> int:
        return MONTH_WORDS[w.rstrip(".")]

    # intervalli: "dal 3 al 10 agosto 2025", "dal 28 luglio al 3 agosto 2024", "da marzo a maggio 2024"
    take(rf" dal?l?'? ?(\d{{1,2}})(?: ({_M})\.?)? (?:al|a|fino al) (\d{{1,2}}) ({_M})\.?(?: ({_Y}|'?\d\d))?(?= )",
         lambda m: _range((month_of(m[2] or m[4]), int(m[1])), (month_of(m[4]), int(m[3])), _y2(m[5]), m[0].strip()))
    take(rf" da ({_M}) a ({_M})(?: ({_Y}))?(?= )", lambda m: _months(month_of(m[1]), month_of(m[2]), _y2(m[3]), m[0].strip()))

    # numeriche: 2025-03-27, 27/3/2025, 27-03-25, 27.3.2025, 27/3
    take(r" (\d{4})-(\d{1,2})-(\d{1,2})(?= )", lambda m: _day(int(m[1]), int(m[2]), int(m[3]), m[0].strip()))
    take(r" (\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})(?= )", lambda m: _day(_y2(m[3]), int(m[2]), int(m[1]), m[0].strip()))
    take(r" (\d{1,2})/(\d{1,2})(?= )", lambda m: _day(None, int(m[2]), int(m[1]), m[0].strip()))
    take(r" anni '?(\d0|\d{3}0)(?= )", lambda m: _decade(m[1], "Anni {}"))   # "anni 2010", "anni '90"

    # feste e stagioni, con o senza anno
    for name, (a, b) in sorted(FIXED.items(), key=lambda kv: -len(kv[0])):
        take(rf" {name}(?: (?:del |nel )?({_Y}))?(?= )", lambda m, n=name, a=a, b=b: _span_md(n, _y2(m[1]), a, b))
    take(rf" pasqua (?:del |nel )?({_Y})(?= )", lambda m: _easter_span(int(m[1]), f"Pasqua {m[1]}"))
    for name, (a, b) in SEASONS.items():
        take(rf" (?:la |lo |l')?(?:{name} scors[ao]|scors[ao] {name})(?= )", lambda m, n=name, a=a, b=b: _last_season(n, today, a, b))
        take(rf" (?:in |d')?{name}(?: (?:del |nel )?({_Y}))?(?= )", lambda m, n=name, a=a, b=b: _span_md(n, _y2(m[1]), a, b))

    # giorno e mese a parole: "27 marzo 2025", "1° maggio", "27 marzo", "primo agosto 2024"
    take(rf" (\d{{1,2}}°?|primo|1o) ({_M})\.?(?: (?:del |nel )?({_Y}|'\d\d))?(?= )", lambda m: _day(
        _y2(m[3]), month_of(m[2]), 1 if m[1] in ("primo", "1o") else int(m[1].rstrip("°")), m[0].strip()))
    # mese (con o senza anno): "marzo 2025", "marzo del 2024", "a marzo"
    take(rf" ({_M})(?: (?:del |nel )?({_Y}|'\d\d))?(?= )", lambda m: _month(
        _y2(m[2]), month_of(m[1]), m[0].strip()) if len(m[1]) >= 4 or m[2] else None)
    take(rf" (?:nel |del )?({_Y})(?= )", lambda m: _year(int(m[1])))   # anno da solo

    day, week, month = dt.timedelta(1), dt.timedelta(today.weekday()), today.replace(day=1)
    last_year = (dt.date(today.year - 1, 1, 1), dt.date(today.year - 1, 12, 31))
    text.relative({
        "oggi": (today, today), "ieri": (today - day, today - day),
        "l'altro ieri": (today - 2 * day, today - 2 * day), "altro ieri": (today - 2 * day, today - 2 * day),
        "questa settimana": (today - week, today), "settimana scorsa": (today - week - 7 * day, today - week - day),
        "questo mese": (month, today), "mese scorso": ((month - day).replace(day=1), month - day),
        "quest'anno": (dt.date(today.year, 1, 1), today), "questo anno": (dt.date(today.year, 1, 1), today),
        "anno scorso": last_year, "l'anno scorso": last_year,
        "ultimo mese": (today - 30 * day, today), "ultima settimana": (today - 7 * day, today),
    }, "la |il |l'")


def _english(text: _Text, today: dt.date) -> None:
    take = text.take
    text.s = " " + " ".join(text.s.replace(",", " ").split()) + " "   # "march 27, 2025"
    D, TO, OF = r"(?:the )?(\d{1,2})(?:st|nd|rd|th)?", r"(?: (?:to|until|till|through) | ?[-–] ?)", r"(?: (?:of |in )?"
    year = rf"{OF}({_Y}|'\d\d))?(?= )"

    def month_of(w: str) -> int:
        return MONTH_WORDS_EN[w.rstrip(".")]

    def nice(m) -> str:  # "3 to 10 august" -> "3 to 10 August"
        return re.sub(rf"\b({_ME})\b", lambda x: x[0].capitalize(), m[0].strip())

    # intervalli: "3 to 10 august 2025", "from 28 july to 3 august 2024", "august 3-10", "from march to may 2024"
    for start, to in (("(?:from )?", TO), ("between ", " and ")):
        take(rf" {start}{D}(?:(?: of)? ({_ME})\.?)?{to}{D}(?: of)? ({_ME})\.?{year}", lambda m: _range(
            (month_of(m[2] or m[4]), int(m[1])), (month_of(m[4]), int(m[3])), _y2(m[5]), nice(m)))
        take(rf" {start}({_ME})\.? {D}{to}(?:({_ME})\.? )?{D}{year}", lambda m: _range(
            (month_of(m[1]), int(m[2])), (month_of(m[3] or m[1]), int(m[4])), _y2(m[5]), nice(m)))
        take(rf" {start}({_ME}){to}({_ME}){year}", lambda m: _months(month_of(m[1]), month_of(m[2]), _y2(m[3]), nice(m)))

    # numeriche: 2025-03-27, 27/3/2025; con il Mac impostato sugli Stati Uniti 3/8 è l'8 marzo
    def numeric(m, y: int | None) -> Span | None:
        d, mo = (int(m[2]), int(m[1])) if i18n.month_first() else (int(m[1]), int(m[2]))
        return _day(y, mo, d, m[0].strip()) or _day(y, d, mo, m[0].strip())   # 3/27 può essere solo il 27 marzo
    take(r" (\d{4})-(\d{1,2})-(\d{1,2})(?= )", lambda m: _day(int(m[1]), int(m[2]), int(m[3]), m[0].strip()))
    take(r" (\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})(?= )", lambda m: numeric(m, _y2(m[3])))
    take(r" (\d{1,2})/(\d{1,2})(?= )", lambda m: numeric(m, None))
    take(r" (?:the )?'?(\d0|\d{3}0)s(?= )", lambda m: _decade(m[1], "{}s"))   # "the 90s", "2010s"

    # feste e stagioni, con o senza anno; "last summer" è l'ultima già finita
    for name, (a, b) in sorted(FIXED_EN.items(), key=lambda kv: -len(kv[0])):
        words = name.replace("'s", "'?s").replace("s'", "s'?")
        take(rf" (?:at )?{words}{OF}({_Y}))?(?= )", lambda m, n=name, a=a, b=b: _named(n, _y2(m[1]), a, b))
    take(rf" (?:at )?easter{OF}({_Y}))(?= )", lambda m: _easter_span(int(m[1]), f"Easter {m[1]}"))
    for name, (a, b) in SEASONS_EN.items():
        take(rf" last {name}(?= )", lambda m, n=name, a=a, b=b: _last_season(n, today, a, b))
        # "fall" da solo può essere altro: serve l'anno, oppure "in the fall"
        alone = rf" (?:in (?:the )?)?{name}{OF}({_Y}))" + ("(?= )" if name == "fall" else "?(?= )")
        take(alone, lambda m, n=name, a=a, b=b: _span_md(n, _y2(m[1]), a, b))
    take(r" in (?:the )?fall(?= )", lambda m: _span_md("fall", None, *SEASONS_EN["fall"]))

    # giorno e mese, nei due ordini: "27 march 2025", "the 27th of march", "march 27, 2025"
    take(rf" (?:on )?{D}(?: of)? ({_ME})\.?{year}", lambda m: _day(_y2(m[3]), month_of(m[2]), int(m[1]), nice(m)))
    take(rf" (?:on )?({_ME})\.? {D}{year}", lambda m: _day(_y2(m[3]), month_of(m[1]), int(m[2]), nice(m)))
    # mese: "march 2025", "march"; "may" da solo può essere altro, "in may" no
    take(rf" (in )?({_ME})\.?{year}", lambda m: _month(
        _y2(m[3]), month_of(m[2]), nice(m).removeprefix("in ")) if len(m[2]) >= 4 or m[1] or m[3] else None)
    take(rf" (?:in |of |from )?({_Y})(?= )", lambda m: _year(int(m[1])))

    day, week, month = dt.timedelta(1), dt.timedelta(today.weekday()), today.replace(day=1)
    text.relative({
        "today": (today, today), "yesterday": (today - day, today - day),
        "day before yesterday": (today - 2 * day, today - 2 * day),
        "this week": (today - week, today), "last week": (today - week - 7 * day, today - week - day),
        "this month": (month, today), "last month": ((month - day).replace(day=1), month - day),
        "this year": (dt.date(today.year, 1, 1), today),
        "last year": (dt.date(today.year - 1, 1, 1), dt.date(today.year - 1, 12, 31)),
        "past month": (today - 30 * day, today), "past week": (today - 7 * day, today),
    }, "the ")


def _named(name: str, y: int | None, a: tuple[int, int], b: tuple[int, int]) -> Span:
    """Come _span_md, con le maiuscole all'inglese ("New Year's Eve 2024")."""
    span = _span_md(name, y, a, b)
    span.label = " ".join(w[:1].upper() + w[1:] for w in span.label.split())
    return span
