"""House criteria, duplicate detection and the scan loop, without network."""

import json
import unittest
from unittest import mock

from scraper import config, main
from scraper.criteria import footprint, rejection
from scraper.models import Listing
from scraper.notify import format_message
from scraper.seen import SeenIndex, get_changes, refresh
from scraper.sources.olx import OlxSource
from scraper.sources.otodom import OtodomSource


def house(**kw):
    base = dict(id="1", title="T", url="http://u", location="Smolec", source="otodom",
                price=900000, area=150, property_type="dom", storeys=2, otodom_id="ID4abc")
    return Listing(**{**base, **kw})


class TestFootprint(unittest.TestCase):
    def test_stated_in_description_wins(self):
        for text in ("<p>Powierzchnia zabudowy domu: 93,10 m²</p>",
                     "pow. zabudowy ok. 93 m2", "Powierzchnia calkowita zabudowy 93m2"):
            self.assertEqual(footprint(127, 2, text), (93, True), text)

    def test_zoning_text_is_not_a_footprint(self):
        self.assertEqual(footprint(160, 2, "działka 845 m², zabudowy jednorodzinnej 500 m2"), (100, False))

    def test_unknown_storeys_pass(self):
        self.assertEqual(footprint(150, None, ""), (None, False))
        self.assertIsNone(rejection("dom", 150, None))

    def test_threshold(self):
        self.assertIsNone(rejection("dom", 112, 70))
        self.assertIsNotNone(rejection("dom", 110, 69))
        self.assertIsNone(rejection("dzialka", 10, 10))

    def test_total_area_threshold_is_switchable(self):
        with mock.patch.multiple(config, MIN_FOOTPRINT_M2=None, MIN_AREA_M2=70):
            self.assertIsNone(rejection("dom", 80, 50))
            self.assertIsNotNone(rejection("dom", 69, 90))


class TestSources(unittest.TestCase):
    AD = {
        "id": 5, "title": "T", "url": "https://www.olx.pl/d/oferta/dom-CID3-ID1dLnV2.html",
        "location": {"cityName": "Wrocław", "districtName": "Fabryczna"},
        "price": {"regularPrice": {"value": 829000}}, "map": {"lat": 51.1, "lon": 16.9},
        "params": [{"key": "m", "normalizedValue": "84.37"}, {"key": "area", "normalizedValue": "700"},
                   {"key": "floor_select", "normalizedValue": "floor_1"}],
    }

    def test_olx_state(self):
        state = json.dumps({"listing": {"listing": {"ads": [self.AD], "totalPages": 1}}})
        html = f"<script>window.__PRERENDERED_STATE__= {json.dumps(state)};</script>"
        src = OlxSource(property_type="dom")
        ads, pages = src._extract_from_state(html)
        got = src._build_listing(ads[0])
        self.assertEqual(pages, 1)
        self.assertEqual((got.id, got.area, got.storeys, got.price, got.location, got.otodom_id),
                         ("1dLnV2", 84, 2, 829000, "Wrocław, Fabryczna", None))
        self.assertTrue(src._is_west_of_wroclaw(self.AD))
        self.assertFalse(src._is_west_of_wroclaw({"map": {"lon": 17.1}}))

    def test_olx_cross_post_uses_otodom_id(self):
        got = OlxSource()._build_listing(
            {**self.AD, "externalUrl": "https://www.otodom.pl/pl/oferta/dom-x-ID4ErzZ"})
        self.assertEqual((got.id, got.otodom_id), ("ID4ErzZ", "ID4ErzZ"))

    def test_otodom_storeys_and_location(self):
        self.assertEqual(OtodomSource._storeys({"Floors_num": ["ground_floor"], "Garret_type": ["usable"]}), 2)
        self.assertEqual(OtodomSource._storeys({"Floors_num": ["one_floor"], "Garret_type": ["usable"]}), 2)
        self.assertIsNone(OtodomSource._storeys({}))
        loc = {"address": {"city": None, "street": None}, "reverseGeocoding": {"locations": [
            {"fullName": "dolnośląskie"}, {"fullName": "Brzezina, Miękinia, średzki, dolnośląskie"}]}}
        self.assertEqual(OtodomSource()._extract_location({"location": loc}), "Brzezina, Miękinia, średzki")


class TestSeen(unittest.TestCase):
    def test_edited_title_is_the_same_ad(self):
        index = SeenIndex({"stary-tytul-ID4abc": {}, "77": {"otodom_id": "ID4xyz"}})
        self.assertEqual(index.key_for(house(id="99")), "stary-tytul-ID4abc")
        self.assertEqual(index.key_for(house(id="ID4xyz", otodom_id="ID4xyz")), "77")
        self.assertEqual(index.key_for(house(id="1dLnV2", otodom_id=None)), "1dLnV2")

    def test_filling_in_missing_area_is_not_a_change(self):
        self.assertEqual(get_changes({"price": 1, "area": None}, {"price": 1, "area": 80}), {})


    def test_missing_value_is_not_a_change_and_is_kept(self):
        self.assertEqual(get_changes({"price": 1, "area": 2}, {"price": None, "area": 2}), {})
        self.assertEqual(refresh({"price": 1}, {"price": None, "area": 2}), {"price": 1, "area": 2})


class TestScan(unittest.TestCase):
    def scan(self, listings, seen, sent=True):
        source = mock.Mock(property_type="dom")
        source.fetch_listings.return_value = listings
        source.fetch_utilities.return_value = {}
        env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c", "DRY_RUN": ""}
        with mock.patch.multiple(main, build_sources=lambda: [source], load_seen=lambda: seen,
                                 save_seen=mock.DEFAULT, record_scan=mock.DEFAULT,
                                 send_telegram=mock.DEFAULT) as m, mock.patch.dict("os.environ", env):
            m["send_telegram"].return_value = sent
            main.main()
        return m["send_telegram"]

    def test_new_sent_once_and_small_rejected(self):
        seen = {}
        send = self.scan([house(), house(id="ID4abc", source="olx"), house(id="2", otodom_id="ID4z", area=80)], seen)
        self.assertEqual(send.call_count, 1)
        self.assertTrue(seen["2"]["rejected"])
        self.assertEqual(self.scan([house(), house(id="2", otodom_id="ID4z", area=80)], seen).call_count, 0)

    def test_failed_send_is_retried(self):
        seen = {}
        self.scan([house()], seen, sent=False)
        self.assertEqual(seen, {})

    def test_rejected_listing_goes_out_as_new_once_it_fits(self):
        seen = {}
        self.scan([house(area=80)], seen)
        send = self.scan([house(area=200)], seen)
        self.assertEqual(send.call_args.kwargs["changes"], {})
        with mock.patch.object(config, "MIN_FOOTPRINT_M2", 40):
            seen = {}
            with mock.patch.object(config, "MIN_FOOTPRINT_M2", 70):
                self.scan([house(area=80)], seen)
            self.assertEqual(self.scan([house(area=80)], seen).call_count, 1)


class TestMessage(unittest.TestCase):
    def test_footprint_line(self):
        self.assertIn("🏠 Podstawa: ok. 94 m² (szacunek)\n", format_message(house(footprint=94)))
        self.assertIn("🏠 Podstawa: 94 m² (z opisu)\n", format_message(house(footprint=94, footprint_stated=True)))
        self.assertIn("🏠 Podstawa: brak danych", format_message(house()))


if __name__ == "__main__":
    unittest.main()
