"""Le date scritte nella ricerca, in italiano e in inglese."""
import datetime as dt
import unittest
from unittest import mock

from lollos import dates, i18n, vocab

TODAY = dt.date(2026, 12, 29)


def days(q: str, lang: str, us: bool = False):
    """[(inizio, fine)] trovati nel testo (anno None = tutti gli anni) e testo rimasto."""
    with mock.patch.object(i18n, "_current", lang), mock.patch.object(i18n, "month_first", lambda: us):
        spans, rest = dates.parse(q, TODAY)
    return [(s.start, s.end) for s in spans], rest


class Date(unittest.TestCase):
    def same(self, lang: str, start, end, *queries: str, rest: str = "", us: bool = False):
        for q in queries:
            with self.subTest(q):
                self.assertEqual(days(q, lang, us), ([(start, end)], rest))

    def test_giorno(self):
        d = (2025, 3, 27)
        self.same("it", d, d, "27 marzo 2025", "27/3/25", "27.3.2025", "2025-03-27", "27 mar 2025", "27 marzo '25")
        self.same("en", d, d, "27 march 2025", "March 27, 2025", "the 27th of march 2025", "27/3/2025", "3/27/2025", "2025-03-27")

    def test_ordine_americano(self):
        self.same("en", (2025, 8, 3), (2025, 8, 3), "3/8/2025")
        self.same("en", (2025, 3, 8), (2025, 3, 8), "3/8/2025", us=True)

    def test_intervalli(self):
        a, b = (2025, 8, 3), (2025, 8, 10)
        self.same("it", a, b, "dal 3 al 10 agosto 2025", "dal 3 al 10 ago '25")
        self.same("en", a, b, "from 3 to 10 august 2025", "august 3-10, 2025", "between 3 and 10 august 2025")
        self.same("it", (2024, 12, 30), (2025, 1, 2), "dal 30 dicembre al 2 gennaio 2025")
        self.same("en", (2024, 3, 1), (2024, 5, 31), "from march to may 2024", "march-may 2024")

    def test_feste_e_stagioni(self):
        self.same("it", (2024, 12, 24), (2024, 12, 26), "natale 2024")
        self.same("en", (2024, 12, 24), (2024, 12, 26), "christmas 2024")
        self.same("it", (2025, 4, 20), (2025, 4, 21), "pasqua 2025")
        self.same("en", (2025, 4, 20), (2025, 4, 21), "easter 2025")
        self.same("en", (2026, 6, 21), (2026, 9, 22), "last summer", "summer 2026")
        self.same("it", (2026, 6, 21), (2026, 9, 22), "estate scorsa", "l'estate scorsa", "estate 2026")
        self.same("it", (2025, 12, 21), (2026, 3, 20), "inverno scorso", "lo scorso inverno")
        self.same("en", (2025, 12, 21), (2026, 3, 20), "last winter")
        self.same("en", (1990, 1, 1), (1999, 12, 31), "the 90s", "1990s")

    def test_rispetto_a_oggi(self):
        self.same("it", (2026, 11, 1), (2026, 11, 30), "mese scorso")
        self.same("en", (2026, 11, 1), (2026, 11, 30), "last month")
        self.same("en", (2026, 12, 28), (2026, 12, 28), "yesterday")

    def test_resto_della_ricerca(self):
        self.same("it", (2025, 1, 1), (2025, 12, 31), "pizza roma 2025", rest="pizza roma")
        self.same("en", (None, 6, 1), (None, 6, 30), "sunset in june", rest="sunset")

    def test_parole_che_non_sono_date(self):
        # una parola simile a una data ma non accettata mandava la ricerca in un ciclo senza fine
        for lang, q in (("it", "mag"), ("it", "set"), ("it", "pasqua"), ("it", "31/2/2024"), ("it", "via 20 settembre"),
                        ("en", "may"), ("en", "fall"), ("en", "31 february"), ("en", "waterfall")):
            with self.subTest(q):
                self.assertEqual(days(q, lang), ([], q))


class Categorie(unittest.TestCase):
    def test_prima_la_lingua_dell_app(self):
        with mock.patch.object(i18n, "_current", "it"):
            self.assertEqual((vocab.find("camera"), vocab.find("dogs")), ("camere", "cani"))
        with mock.patch.object(i18n, "_current", "en"):
            self.assertEqual((vocab.find("camera"), vocab.find("cani")), ("fotocamere", "cani"))


if __name__ == "__main__":
    unittest.main()
