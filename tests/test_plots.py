import unittest
from unittest import mock

from scraper import config
from scraper.criteria import rejection, sewage
from scraper.main import enrich
from scraper.models import Listing
from scraper.notify import format_message


class TestSewage(unittest.TestCase):
    """Phrases taken from real ads (2026-12)."""

    def check(self, expected, text, media=None):
        self.assertEqual(sewage(text, media)[0], expected, text)

    def test_available(self):
        self.check("yes", "Dostępne media to prąd, woda, gaz i kanalizacja.")
        self.check("yes", "wod a w drodze obok dzialki -kanalizacja ok 30mb")
        self.check("yes", "w drodze sieci: energetyczna, wodociągowa, kanalizacyjna, gazowa")
        self.check("yes", "Woda: brak przyłącza, kanalizacja w drodze")
        self.check("yes", "wyposażona w kanalizację sanitarną i deszczową")
        self.check("yes", "Piękna działka", ["water", "sewage"])

    def test_absent(self):
        self.check("no", "kanalizacja sanitarna – brak istniejącej sieci")
        self.check("no", "brak gazu i kanalizacji")
        self.check("no", "prąd, woda, szambo na działce")
        self.check("no", "", ["water", "cesspool"])

    def test_planned(self):
        self.check("planned", "studnia kanalizacja w planach gminy")
        self.check("planned", "kanalizacja w trakcie realizacji przez gminę", ["sewage"])
        self.check("planned", "prąd, woda (kanalizacja powstanie w przeciągu około 3&nbsp;lat)")
        self.check("planned", "gaz za dwa lata będzie podłączona kanalizacja")
        self.check("planned", "w planach gminy budowa kanalizacji")
        self.check("planned", "planowana możliwość podłączenia do kanalizacji")

    def test_not_mentioned(self):
        self.check("unknown", "Media: prąd i woda", ["water", "electricity"])
        self.check("unknown", "w ulicy kanalizacja deszczowa")


class TestPlotCriteria(unittest.TestCase):
    def test_sewage_is_required(self):
        self.assertIsNone(rejection({"type": "dzialka", "area": 900, "sewage": "yes"}))
        for status in ("no", "planned", "unknown"):
            self.assertIsNotNone(rejection({"type": "dzialka", "area": 900, "sewage": status}))
        with mock.patch.object(config, "SEND_IF_SEWAGE_UNKNOWN", True):
            self.assertIsNone(rejection({"type": "dzialka", "area": 900, "sewage": "unknown"}))
            self.assertIsNotNone(rejection({"type": "dzialka", "area": 900, "sewage": "no"}))

    def test_unchecked_auctions_pass_and_size_is_enforced(self):
        self.assertIsNone(rejection({"type": "dzialka", "area": 900, "sewage": None}))
        self.assertIsNone(rejection({"type": "dzialka", "area": 800, "sewage": "yes"}))
        self.assertIsNotNone(rejection({"type": "dzialka", "area": 799, "sewage": "yes"}))

    def test_message_quotes_the_ad(self):
        plot = Listing(id="1", title="T", url="http://u", location="L", source="olx", area=900,
                       description="woda & kanalizacja w drodze")
        source = mock.Mock()
        source.fetch_utilities.return_value = {"water": True, "sewage": False}
        enrich(plot, source)
        text = format_message(plot)
        self.assertIn("Kanalizacja: ✅\n🔎 Kanalizacja wg ogłoszenia: „woda &amp; kanalizacja w drodze”\n\n", text)


if __name__ == "__main__":
    unittest.main()
