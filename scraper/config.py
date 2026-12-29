"""What we are looking for. Change the search criteria here."""

from scraper.sources.bip_wroclaw import BipWroclawSource
from scraper.sources.licytacje import LicytacjeSource
from scraper.sources.olx import HOUSE_SEARCH_URL as OLX_HOUSE_URL
from scraper.sources.olx import OlxSource
from scraper.sources.otodom import HOUSE_SEARCH_URL as OTODOM_HOUSE_URL
from scraper.sources.otodom import OtodomSource

SEARCH_HOUSES = True
SEARCH_PLOTS = False  # building plots on OLX and Otodom
SEARCH_AUCTIONS = False  # plots from bailiff auctions and Wrocław city tenders

# Minimum footprint of the house in m² ("w podstawie"). None turns it off.
MIN_FOOTPRINT_M2 = 50
# Minimum total floor area in m², independent of the footprint. None turns it off.
MIN_AREA_M2 = None

# Only houses in the area of the postal-code maps, see scraper/area.py.
LIMIT_TO_AREA = True

# Highest asking price of a house in PLN. Otodom's HOUSE_SEARCH_URL caps at
# 1.8 million, so going above that means changing the URL too.
MAX_HOUSE_PRICE = 1_500_000

# Only houses to renovate, according to the ad.
REQUIRE_RENOVATION = True
# Water, electricity and mains sewerage must be connected, not just "in the road".
# A septic tank does not count as sewerage.
REQUIRE_CONNECTIONS = True
# What to do when the ad does not confirm one of them: True sends it with a warning.
SEND_IF_CONNECTIONS_UNKNOWN = True

# Minimum plot size in m². The portal URLs also ask for at least 800, so going
# lower means changing PLOT_SEARCH_URL in both sources too.
MIN_PLOT_AREA_M2 = 800
# A plot must have mains sewerage according to the ad.
REQUIRE_SEWAGE = True
# What to do when the ad says nothing about sewerage: True sends it anyway.
SEND_IF_SEWAGE_UNKNOWN = False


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
        sources += [OtodomSource(), OlxSource()]
    if SEARCH_AUCTIONS:
        sources += [LicytacjeSource(), BipWroclawSource()]
    return sources
