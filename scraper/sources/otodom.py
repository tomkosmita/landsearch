import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from curl_cffi import requests
from bs4 import BeautifulSoup

from scraper.area import otodom_params, place
from scraper.models import Listing
from scraper.sources.base import BaseSource

logger = logging.getLogger(__name__)

# URL provided by user — geometry parameter already constrains to western Wrocław area.
# Switched viewType=map → viewType=listing so the page renders listing cards with __NEXT_DATA__.
PLOT_SEARCH_URL = (
    "https://www.otodom.pl/pl/wyniki/sprzedaz/dzialka/cala-polska"
    "?limit=36"
    "&priceMax=600000"
    "&plotType=%5BBUILDING%5D"
    "&areaMin=800"
    "&by=LATEST&direction=DESC"
    "&viewType=listing"
    "&mapBounds=17.06485494854292%2C51.26690848997079%2C16.737325051457084%2C51.03259538286027"
    "&geometry=e_cwHg%7CifBg%5EoMkj%40_k%40sjDsgG%7DWcQgm%40_Om%5ClDoq%40lWcVxX_Qd%5Cy%5EfkBkZrdEp_%40rtHziBr%7EG%7Cb%40tr%40faAjm%40jfAhFfzAoWj%7DEenBlu%40is%40%7CcDihGrGgd%40qEimAoc%40wiBeSaYqr%40_QamCpEacB_V"
)

# Houses: the area comes from scraper/area.py (postal-code maps from the user,
# 2026-12-29; the user's earlier, more western polygon is in git history).
# Newest first and detached only; other criteria live in config.py/criteria.py.
HOUSE_SEARCH_URL = (
    "https://www.otodom.pl/pl/wyniki/sprzedaz/dom/cala-polska"
    "?limit=36"
    "&ownerTypeSingleSelect=ALL"
    "&priceMax=1800000"
    "&buildingType=%5BDETACHED%5D"
    "&by=LATEST&direction=DESC"
    "&viewType=listing"
) + otodom_params()

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pl-PL,pl;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}

MAX_PAGES = 5

# Otodom "Liczba pięter" → storeys above ground
STOREYS = {"ground_floor": 1, "one_floor": 2, "two_floors": 3, "more": 4}

UTILITY_PATTERNS = {
    "water": ["woda", "wodociąg", "wodociag"],
    "gas": ["gaz"],
    "electricity": ["prąd", "prad", "energia elektryczna", "elektryczn"],
    "sewage": ["kanalizacja"],
}


class OtodomSource(BaseSource):
    def __init__(
        self,
        search_url: str = PLOT_SEARCH_URL,
        property_type: str = "dzialka",
    ) -> None:
        self.search_url = search_url
        self.property_type = property_type
        self.session = requests.Session(impersonate="chrome120")
        self.session.headers.update(HEADERS)

    def fetch_listings(self) -> List[Listing]:
        # Otodom uses cookies set on homepage
        self._get_html("https://www.otodom.pl/")

        raw_listings: List[dict] = []
        for page in range(1, MAX_PAGES + 1):
            html = self._get_html(self.search_url + (f"&page={page}" if page > 1 else ""))
            if html is None:
                break
            raw_listings += self._extract_from_next_data(html)
            if page >= self._total_pages(html):
                break

        if not raw_listings:
            logger.warning("No listings extracted from Otodom search page")
            return []

        results: Dict[str, Listing] = {}
        for raw in raw_listings:
            listing = self._build_listing(raw)
            if listing:
                results.setdefault(listing.id, listing)  # promoted ads repeat across pages

        return list(results.values())

    def _get_html(self, url: str, retries: int = 3) -> Optional[str]:
        delays = [2, 8, 32]
        for attempt in range(retries):
            try:
                resp = self.session.get(url, timeout=30)
                if resp.status_code == 200:
                    return resp.text
                logger.warning("Otodom returned %d for %s", resp.status_code, url)
                if attempt < retries - 1:
                    time.sleep(delays[attempt])
            except Exception as e:
                logger.warning("Request error for %s: %s", url, e)
                if attempt < retries - 1:
                    time.sleep(delays[attempt])
        return None

    @staticmethod
    def _total_pages(html: str) -> int:
        match = re.search(r'"totalPages":(\d+)', html)
        return int(match.group(1)) if match else 1

    def _extract_from_next_data(self, html: str) -> List[dict]:
        """Extract listings from Next.js __NEXT_DATA__ script tag."""
        soup = BeautifulSoup(html, "lxml")
        script = soup.find("script", id="__NEXT_DATA__")
        if not script or not script.string:
            logger.warning("__NEXT_DATA__ script tag not found on Otodom page")
            return []

        try:
            data = json.loads(script.string)
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("Failed to parse __NEXT_DATA__: %s", e)
            return []

        # Otodom structure: pageProps.data.searchAds.items
        try:
            items = (
                data["props"]["pageProps"]["data"]["searchAds"]["items"]
            )
            if isinstance(items, list):
                return items
        except (KeyError, TypeError):
            pass

        # Fallback: recursive search for "items" list containing listing objects
        return self._find_items(data)

    def _find_items(self, obj) -> List[dict]:
        """Recursively find a list that looks like listings."""
        if isinstance(obj, dict):
            if "items" in obj and isinstance(obj["items"], list):
                items = obj["items"]
                if items and isinstance(items[0], dict) and "slug" in items[0]:
                    return items
            for v in obj.values():
                result = self._find_items(v)
                if result:
                    return result
        return []

    def _build_listing(self, raw: dict) -> Optional[Listing]:
        try:
            listing_id = str(raw.get("id", ""))
            if not listing_id:
                return None

            slug = raw.get("slug", "")
            url = f"https://www.otodom.pl/pl/oferta/{slug}" if slug else ""
            if not url:
                url = raw.get("url", "")

            price_data = raw.get("totalPrice") or raw.get("price", {})
            price = None
            if isinstance(price_data, dict):
                price = price_data.get("value")
            elif isinstance(price_data, (int, float)):
                price = int(price_data)

            area = raw.get("areaInSquareMeters") or raw.get("area")
            if area:
                area = int(area)

            otodom_match = re.search(r"-(ID\w+)$", slug)
            location = self._extract_location(raw)
            title = raw.get("title", "Dom / działka na sprzedaż")

            return Listing(
                id=listing_id,
                title=title,
                url=url,
                location=location,
                source="otodom",
                price=int(price) if price else None,
                area=area,
                utilities={},
                property_type=self.property_type,
                otodom_id=otodom_match.group(1) if otodom_match else None,
            )
        except Exception as e:
            logger.debug("Failed to build Otodom listing from %s: %s", raw.get("id"), e)
            return None

    def _extract_location(self, raw: dict) -> str:
        loc = raw.get("location", {})
        if not isinstance(loc, dict):
            return ""
        addr = loc.get("address") or {}
        city = addr.get("city", {}).get("name", "") if isinstance(addr.get("city"), dict) else ""
        street = addr.get("street", {}).get("name", "") if isinstance(addr.get("street"), dict) else ""
        if not city:
            # Otodom stopped filling address.city; the most precise named place
            # is the last entry, e.g. "Brzezina, Miękinia, średzki, dolnośląskie".
            places = (loc.get("reverseGeocoding") or {}).get("locations") or []
            if places:
                city = places[-1].get("fullName", "").removesuffix(", dolnośląskie")
        parts = [p for p in [city, street] if p]
        return ", ".join(parts)

    def fetch_utilities(self, url: str) -> Dict[str, Any]:
        time.sleep(1)
        html = self._get_html(url)
        return self.parse_details(html) if html else {}

    def parse_details(self, html: str) -> Dict[str, Any]:
        """Read utilities and details from an ad page (also used for OLX cross-posts)."""
        soup = BeautifulSoup(html, "lxml")

        # Try __NEXT_DATA__ first (structured, reliable)
        script = soup.find("script", id="__NEXT_DATA__")
        if script and script.string:
            try:
                data = json.loads(script.string)
                ad = (
                    data.get("props", {})
                    .get("pageProps", {})
                    .get("ad", {})
                )
                target = ad.get("target") or {}
                details = {
                    "_description": ad.get("description") or "",
                    "_storeys": self._storeys(target),
                }
                media = target.get("Media_types")
                details["_media"] = media
                details["_place"], details["_location"] = self._place(ad)
                details["_condition"] = (target.get("Construction_status") or [None])[0]
                if media:
                    return {k: k in media for k in UTILITY_PATTERNS} | details
                # Look in characteristics / features / description
                text = json.dumps(ad, ensure_ascii=False).lower()
                return self._match_utilities(text) | details
            except (json.JSONDecodeError, ValueError, TypeError):
                pass

        # Fallback: plain text search
        page_text = soup.get_text(" ", strip=True).lower()
        return self._match_utilities(page_text)

    def _place(self, ad: dict) -> Tuple[Optional[str], Optional[str]]:
        """Position against the search area and the location text, None if not given."""
        loc = ad.get("location") or {}
        location = self._extract_location(ad) or None
        if not location:
            return None, None
        levels = {x.get("locationLevel") for x in (loc.get("reverseGeocoding") or {}).get("locations") or []}
        coords = loc.get("coordinates") or {}
        named = "Wrocław" not in location or "residential" in levels
        street = bool((loc.get("address") or {}).get("street"))
        return place(
            location, coords.get("latitude"), coords.get("longitude"), exact=named or street
        ), location

    @staticmethod
    def _storeys(target: dict) -> Optional[int]:
        storeys = STOREYS.get((target.get("Floors_num") or [None])[0])
        if storeys == 1 and "usable" in (target.get("Garret_type") or []):
            return 2  # single storey plus a lived-in attic
        return storeys

    def _match_utilities(self, text: str) -> Dict[str, bool]:
        return {
            utility: any(kw in text for kw in keywords)
            for utility, keywords in UTILITY_PATTERNS.items()
        }
