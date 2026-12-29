import logging
import os
import sys

from scraper.config import build_sources
from scraper.criteria import connections, footprint, house_sewage, rejection, renovation, sewage
from scraper.notify import format_message, send_telegram
from scraper.seen import SeenIndex, get_changes, load_seen, make_snapshot, refresh, save_seen
from scraper.summary import record_scan

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


def enrich(listing, source) -> None:
    """Fetch the detail page and fill in utilities, corrected fields and footprint."""
    u = source.fetch_utilities(listing.url)
    listing.utilities = u
    # BIP takes these from the detail page; Otodom only the last two.
    for key, field in (
        ("_price", "price"), ("_location", "location"), ("_area", "area"),
        ("_storeys", "storeys"), ("_description", "description"),
        ("_place", "place"),
    ):
        value = u.pop(key, None)
        if value is not None:
            setattr(listing, field, value)
    media = u.pop("_media", None)
    condition = u.pop("_condition", None)
    text = f"{listing.title} | {listing.description}"
    if listing.property_type == "dom":
        listing.footprint, listing.footprint_stated = footprint(
            listing.area, listing.storeys, listing.description
        )
        listing.renovation, listing.renovation_quote = renovation(text, condition)
        listing.connections, listing.unconfirmed = connections(text, media)
        listing.sewage, listing.sewage_quote = house_sewage(text, media)
        u["sewage"] = listing.sewage == "yes"
        if listing.sewage == "unknown":
            listing.unconfirmed.append("kanalizacja")
        if listing.connections != "no":
            u["water"] = "woda" not in listing.unconfirmed
            u["electricity"] = "prąd" not in listing.unconfirmed
    elif listing.source in ("olx", "otodom"):
        listing.sewage, listing.sewage_quote = sewage(text, media)
        u["sewage"] = listing.sewage == "yes"


def main() -> None:
    dry_run = os.environ.get("DRY_RUN", "").lower() == "true"
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if not dry_run and (not token or not chat_id):
        logger.error("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set")
        sys.exit(1)

    seen = load_seen()
    index = SeenIndex(seen)
    logger.info("Loaded %d seen listing IDs", len(seen))

    sent_count = 0
    rejected_count = 0
    source_counts: dict = {}
    handled = set()  # Otodom IDs already processed in this run

    for source in build_sources():
        logger.info("Fetching from %s", type(source).__name__)
        try:
            listings = source.fetch_listings()
        except Exception as e:
            logger.error("Error fetching from %s: %s", type(source).__name__, e)
            listings = []

        logger.info("Fetched %d listings", len(listings))
        prop_type = getattr(source, "property_type", "dzialka")
        source_key = listings[0].source if listings else type(source).__name__.lower().replace("source", "")
        source_counts[(source_key, prop_type)] = len(listings)

        for listing in listings:
            if listing.otodom_id:
                if listing.otodom_id in handled:
                    continue
                handled.add(listing.otodom_id)

            key = index.key_for(listing)
            old = seen.get(key)
            changes = {}
            if old is not None:
                # One Otodom ad can be listed both as a plot and as a house.
                if old.get("type", "dzialka") != listing.property_type and "type" in old:
                    continue
                changes = get_changes(old, make_snapshot(listing))
                was_rejected = old.get("rejected", False)
                if not changes and not (
                    was_rejected
                    and rejection(refresh(old, make_snapshot(listing))) is None
                ):
                    seen[key] = refresh(old, make_snapshot(listing))
                    continue
                if was_rejected:
                    changes = {}  # never announced, so it goes out as a new listing

            # Price is already known here; skip the detail page if it rules the listing out.
            reason = rejection(make_snapshot(listing))
            if not reason:
                enrich(listing, source)
                reason = rejection(make_snapshot(listing))
            snapshot = make_snapshot(listing)
            if reason:
                rejected_count += old is None
                logger.info("Rejected %s (%s): %s", key, reason, listing.url)
                seen[key] = {**snapshot, "rejected": True}
                continue

            if dry_run:
                logger.info("DRY RUN, would send:\n%s", format_message(listing, changes))
                sent = True
            else:
                sent = send_telegram(listing, token, chat_id, changes=changes)
            if sent:
                sent_count += 1
                seen[key] = snapshot
                logger.info("Sent %s %s: %s", "modified" if changes else "new", key, listing.title)
            else:
                # Left out of seen, so the next run tries again.
                logger.warning("Failed to send listing %s", key)

    logger.info(
        "Done. Sent %d notifications, rejected %d. Total seen: %d", sent_count, rejected_count, len(seen)
    )
    if dry_run:
        logger.info("DRY RUN: state not saved: %s", source_counts)
        return
    save_seen(seen)
    record_scan(source_counts, sent_count, rejected_count)


if __name__ == "__main__":
    main()
