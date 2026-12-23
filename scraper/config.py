"""What we are looking for. Change the search criteria here."""

from scraper.sources.bip_wroclaw import BipWroclawSource
from scraper.sources.licytacje import LicytacjeSource
from scraper.sources.olx import HOUSE_SEARCH_URL as OLX_HOUSE_URL
from scraper.sources.olx import OlxSource
from scraper.sources.otodom import HOUSE_SEARCH_URL as OTODOM_HOUSE_URL
from scraper.sources.otodom import OtodomSource

SEARCH_HOUSES = True
SEARCH_PLOTS = False  # True brings back plots: OLX, Otodom, bailiff auctions, BIP

# Minimum footprint of the house in m² ("w podstawie"). None turns it off.
MIN_FOOTPRINT_M2 = 70
# Minimum total floor area in m², independent of the footprint. None turns it off.
MIN_AREA_M2 = None


def build_sources() -> list:
    sources = []
    if SEARCH_HOUSES:
        # Otodom first: most OLX houses are cross-posted Otodom ads, and Otodom's
        # detail page is the one with storeys and attic.
        sources += [
            OtodomSource(search_url=OTODOM_HOUSE_URL, property_type="dom"),
            OlxSource(search_url=OLX_HOUSE_URL, property_type="dom", default_title="Dom wolnostojący"),
        ]
    if SEARCH_PLOTS:
        sources += [OlxSource(), OtodomSource(), LicytacjeSource(), BipWroclawSource()]
    return sources
