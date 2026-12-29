import unittest
from urllib.parse import unquote

from scraper.area import OUTLINE, _polyline, otodom_params, place
from scraper.criteria import rejection
from scraper.sources.olx import OlxSource
from scraper.sources.otodom import OtodomSource


class TestPlace(unittest.TestCase):
    def test_inside(self):
        for name, lat, lon in (
            ("Leśnica", 51.1475, 16.8679), ("Stabłowice", 51.1581, 16.9053), ("Maślice", 51.1675, 16.9229),
            ("Żerniki", 51.1227, 16.9229), ("Strachowice", 51.1167, 16.9), ("Lipa Piotrowska", 51.175, 17.0),
        ):
            self.assertEqual(place(f"{name}, Wrocław", lat, lon), "in", name)
        self.assertEqual(place("Psary", 51.1824, 17.0286), "in")

    def test_outside(self):
        self.assertEqual(place("Wrocław, Fabryczna", 51.0841, 16.9932), "out")  # Grabiszyn
        self.assertEqual(place("Wrocław, Psie Pole", 51.1604, 17.1328), "out")  # Zakrzów
        self.assertEqual(place("Wrocław, Krzyki", None, None, False), "out")

    def test_villages_with_other_codes_are_out_even_inside_the_outline(self):
        self.assertEqual(place("Wilkszyn, Miękinia, średzki", 51.19, 16.862), "out")
        self.assertEqual(place("Żurawiniec", 51.1753, 16.815), "out")

    def test_district_only_is_unclear_and_sent(self):
        raw = {"map": {"lat": 51.12232, "lon": 16.93842, "radius": 7}}
        self.assertEqual(OlxSource._place(raw, "Wrocław, Fabryczna"), "unclear")
        self.assertIsNone(rejection({"type": "dom", "place": "unclear"}))
        self.assertIsNotNone(rejection({"type": "dom", "place": "out"}))

    def test_otodom_ad(self):
        ad = {"location": {
            "coordinates": {"latitude": 51.158134, "longitude": 16.905334}, "address": {"street": None},
            "reverseGeocoding": {"locations": [
                {"locationLevel": "district", "fullName": "Fabryczna, Wrocław, dolnośląskie"},
                {"locationLevel": "residential", "fullName": "Stabłowice, Fabryczna, Wrocław, dolnośląskie"}]}}}
        self.assertEqual(OtodomSource()._place(ad), ("in", "Stabłowice, Fabryczna, Wrocław"))
        ad["location"]["reverseGeocoding"]["locations"].pop()
        self.assertEqual(OtodomSource()._place(ad)[0], "unclear")


class TestOtodomGeometry(unittest.TestCase):
    def test_reference_polyline(self):
        # Example from Google's description of the format.
        self.assertEqual(_polyline([(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]),
                         "_p~iF~ps|U_ulLnnqC_mqNvxq`@")

    def test_params(self):
        self.assertIn("mapBounds=17.0508,51.201,16.7998,51.1089", unquote(otodom_params()))
        self.assertEqual(len(OUTLINE), 8)


if __name__ == "__main__":
    unittest.main()
