import html
import logging
import time
from typing import Dict, List, Optional, Tuple

from curl_cffi import requests

from scraper.models import Listing

logger = logging.getLogger(__name__)

YES = "✅"
NO = "❌"


def _fmt_price(price: Optional[int]) -> str:
    if price is None:
        return "brak ceny"
    return f"{price:,}".replace(",", " ") + " zł"


def _fmt_area(area: Optional[int]) -> str:
    return f"{area} m²" if area else "brak danych"


def _fmt_footprint(listing: Listing) -> str:
    """Footprint line for houses; empty for other property types."""
    if getattr(listing, "property_type", "dzialka") != "dom":
        return ""
    if not listing.footprint:
        return "🏠 Podstawa: brak danych, sprawdź w ogłoszeniu\n"
    if listing.footprint_stated:
        return f"🏠 Podstawa: {listing.footprint} m² (z opisu)\n"
    return f"🏠 Podstawa: ok. {listing.footprint} m² (szacunek)\n"


def _fmt_renovation(listing: Listing) -> str:
    """What a house ad says about its condition; empty when not to be renovated."""
    if not listing.renovation_quote:
        return ""
    return f"🔨 Remont: {html.escape(listing.renovation_quote)}\n"


def _fmt_place(listing: Listing) -> str:
    if listing.place != "unclear":
        return ""
    return "⚠️ Ogłoszenie nie podaje osiedla. Sprawdź, czy to szukany obszar\n"


def _fmt_unconfirmed(listing: Listing) -> str:
    if not listing.unconfirmed:
        return ""
    return f"⚠️ Ogłoszenie nie potwierdza: {', '.join(listing.unconfirmed)}. Sprawdź podłączenie\n"


def _fmt_sewage(listing: Listing) -> str:
    """What a plot ad says about sewerage; empty when it was not checked."""
    if not listing.sewage_quote:
        return ""
    return f"🔎 Kanalizacja wg ogłoszenia: „{html.escape(listing.sewage_quote)}”\n"


def _fmt_utilities(u: dict) -> str:
    if not u:
        return "brak danych o mediach"
    return (
        f"💧 Woda: {YES if u.get('water') else NO}  "
        f"⛽ Gaz: {YES if u.get('gas') else NO}  "
        f"⚡ Prąd: {YES if u.get('electricity') else NO}  "
        f"🚿 Kanalizacja: {YES if u.get('sewage') else NO}"
    )


_SOURCE_LABELS = {
    "olx": "OLX",
    "otodom": "Otodom",
    "licytacje": "⚖️ Licytacja komornicza",
    "bip_wroclaw": "🏛️ Przetarg gminny (Wrocław BIP)",
    "bipwroclaw": "🏛️ Przetarg gminny (Wrocław BIP)",  # fallback when source returns 0 listings
}

_TYPE_NEW_HEADER = {
    "dzialka": "🌳 Nowa działka",
    "dom": "🏡 Nowy dom",
}

_TYPE_PLURAL = {
    "dzialka": "działki",
    "dom": "domy",
}


def send_message(text: str, token: str, chat_id: str) -> bool:
    """POST one HTML message to Telegram. Retries on 429; used by every sender."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for attempt in range(3):
        try:
            resp = requests.post(
                url,
                json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
                timeout=15,
            )
            if resp.ok:
                return True
            if resp.status_code == 429:
                retry_after = resp.json().get("parameters", {}).get("retry_after", 15)
                logger.warning("Telegram rate limit, sleeping %ds", retry_after)
                time.sleep(retry_after + 1)
                continue
            logger.error("Telegram error %d: %s", resp.status_code, resp.text[:200])
            return False
        except Exception as e:
            logger.error("Telegram request failed: %s", e)
            return False
    return False


def format_message(
    listing: Listing,
    changes: Optional[Dict[str, Tuple[Optional[int], Optional[int]]]] = None,
) -> str:
    source_label = _SOURCE_LABELS.get(listing.source, listing.source.upper())

    if changes:
        header = f"🔄 Zmiana ogłoszenia — {source_label}"
        change_lines = []
        if "price" in changes:
            old, new = changes["price"]
            change_lines.append(f"💰 {_fmt_price(new)}  <s>{_fmt_price(old)}</s>")
        else:
            change_lines.append(f"💰 {_fmt_price(listing.price)}")
        if "area" in changes:
            old, new = changes["area"]
            change_lines.append(f"📐 {_fmt_area(new)}  <s>{_fmt_area(old)}</s>")
        else:
            change_lines.append(f"📐 {_fmt_area(listing.area)}")
        details = "\n".join(change_lines)
    else:
        property_type = getattr(listing, "property_type", "dzialka")
        new_label = _TYPE_NEW_HEADER.get(property_type, "🆕 Nowe ogłoszenie")
        header = f"{new_label} — {source_label}"
        details = f"💰 {_fmt_price(listing.price)}\n📐 {_fmt_area(listing.area)}"

    return (
        f"<b>{header}</b>\n"
        f"📍 {listing.location}\n"
        f"{_fmt_place(listing)}"
        f"{details}\n"
        f"{_fmt_footprint(listing)}"
        f"{_fmt_renovation(listing)}"
        f"{_fmt_utilities(listing.utilities)}\n"
        f"{_fmt_unconfirmed(listing)}"
        f"{_fmt_sewage(listing)}\n"
        f'<a href="{listing.url}">Zobacz ogłoszenie ›</a>'
    )


def format_summary(scans: List[dict]) -> str:
    """Daily summary of the scans recorded by scraper/summary.py, oldest first."""
    lines = ["🔍 <b>Podsumowanie dnia</b>"]
    if not scans:
        lines.append("⚠️ Od ostatniego podsumowania nie było żadnego skanu")
        return "\n".join(lines)
    lines.append(f"Skany: {len(scans)}. Ogłoszenia w ostatnim:")
    for source, property_type, count in scans[-1]["counts"]:
        label = _SOURCE_LABELS.get(source, source)
        type_label = _TYPE_PLURAL.get(property_type, property_type)
        lines.append(f"  {label} — {type_label}: {count or '0 ⚠️ sprawdź źródło'}")
    lines.append(f"📬 Nowe/zmienione: {sum(s['sent'] for s in scans)}")
    rejected = sum(s["rejected"] for s in scans)
    if rejected:
        lines.append(f"🚫 Nowe poza kryteriami: {rejected}")
    return "\n".join(lines)


def send_telegram(
    listing: Listing,
    token: str,
    chat_id: str,
    changes: Optional[Dict[str, Tuple[Optional[int], Optional[int]]]] = None,
) -> bool:
    return send_message(format_message(listing, changes), token, chat_id)
