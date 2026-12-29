"""Send the N most recent listings from all sources to Telegram.

Does NOT touch seen_ids.json — purely a read-only snapshot for human review.
"""

import itertools
import logging
import os
import sys
import time

from scraper.config import build_sources
from scraper.criteria import rejection
from scraper.main import enrich
from scraper.models import Listing
from scraper.notify import format_message, send_message
from scraper.seen import make_snapshot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)

MAX_LISTINGS = int(os.environ.get("LIMIT") or 15)
PROPERTY_TYPE = os.environ.get("PROPERTY_TYPE", "")  # "dom", "dzialka" or empty for both


def _select(groups: list[list], limit: int) -> list[Listing]:
    """Take matching listings round-robin, so no single source crowds out the rest."""
    result: list[Listing] = []
    handled = set()
    for round_items in itertools.zip_longest(*groups):
        for item in round_items:
            if item is None:
                continue
            source, listing = item
            if listing.otodom_id and listing.otodom_id in handled:
                continue
            handled.add(listing.otodom_id)
            if rejection(make_snapshot(listing)):  # e.g. too expensive, no need for details
                continue
            enrich(listing, source)
            if rejection(make_snapshot(listing)):
                continue
            result.append(listing)
            if len(result) >= limit:
                return result
    return result


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        logger.error("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
        sys.exit(1)

    per_source_listings: list[list] = []
    for source in build_sources():
        if PROPERTY_TYPE and getattr(source, "property_type", "dzialka") != PROPERTY_TYPE:
            continue
        name = type(source).__name__
        try:
            listings = source.fetch_listings()
            logger.info("%s: fetched %d listings", name, len(listings))
            per_source_listings.append([(source, listing) for listing in listings])
        except Exception as e:
            logger.error("%s fetch failed: %s", name, e)
            per_source_listings.append([])

    to_send = _select(per_source_listings, MAX_LISTINGS)
    logger.info("Sending %d listings (interleaved across sources)", len(to_send))

    intro = (
        f"🏡 <b>Najnowsze ogłoszenia spełniające kryteria</b>\n"
        f"Pokazuję {len(to_send)} (po kolei z każdego źródła)"
    )
    send_message(intro, token, chat_id)

    for i, listing in enumerate(to_send):
        time.sleep(0.5)
        if send_message(format_message(listing), token, chat_id):
            logger.info("Sent %d/%d: %s", i + 1, len(to_send), listing.title)
        else:
            logger.warning("Failed to send listing %s", listing.id)


if __name__ == "__main__":
    main()
