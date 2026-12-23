"""Checks that the portals cannot do for us: house footprint and plot sewerage.

Footprint: read it from the ad when stated, otherwise estimate it.

Neither portal has a footprint field, so most ads only give floor area and the
number of storeys. An ad with too little data is let through, not dropped.
"""

import html
import re
from typing import List, Optional, Tuple

from scraper import config

# Usable floor area of one storey / footprint (walls, stairs). Three ads that
# stated both (2026-12) gave 0.69, 0.78 and 0.87.
USABLE_SHARE = 0.8

_STATED = re.compile(
    r"pow(?:ierzchni[aię]|\.)?\s+(?:całkowita\s+|calkowita\s+)?zabudowy"
    r"(?:\s+(?:domu|budynku))?\s*(?:[:\-–=]|to|wynosi)?\s*(?:ok\.?|około)?\s*"
    r"(\d{2,4})(?:[.,]\d+)?\s*(?:m2|m²|mkw|m\.?\s?kw)",
    re.IGNORECASE,
)


def footprint(area: Optional[int], storeys: Optional[int], description: str) -> Tuple[Optional[int], bool]:
    """Return (footprint in m², whether the ad states it)."""
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", description or ""))
    match = _STATED.search(text)
    if match:
        return int(match.group(1)), True
    if area and storeys:
        return round(area / storeys / USABLE_SHARE), False
    return None, False


_SEWER = re.compile(r"kanaliz\w*(?!\w*\s+deszczow)", re.IGNORECASE)
# "brak gazu i kanalizacji", but not "brak gazu, kanalizacja w drodze"
_ABSENT_BEFORE = re.compile(r"\b(?:brak|bez|nie ma|nie posiada)\b[^,:]{0,25}$", re.IGNORECASE)
_ABSENT_AFTER = re.compile(r"^\s*(?:sanitarn\w+|miejsk\w+|gminn\w+)?\s*[-–:]?\s*(?:brak|nie ma)\b", re.IGNORECASE)
_PLANNED = re.compile(
    r"w plan|planowan|planuje|w trakcie|w budowie|w realizacji|w przyszło|powstanie|powstaje|"
    r"będzie|bedzie|\bbudow[aęy] (?:sieci )?$|za (?:rok|dwa|trzy|\d)",
    re.IGNORECASE,
)
_NO_SEWER = re.compile(r"\bszamb\w*|przydomow\w+ oczyszczaln\w*", re.IGNORECASE)


def sewage(text: str, media: Optional[List[str]] = None) -> Tuple[str, str]:
    """Does the ad promise mains sewerage? Return (status, quote).

    A sewer in the road or nearby counts as "yes"; the quote goes into the message
    so that it can be judged. The description beats the portal's media field,
    which sellers also tick for a sewer that is only planned.
    """
    text = re.sub(r"</?(?:p|br|li|ul|ol|div)\b[^>]*>", " | ", text or "", flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))

    confirmed = ""
    for clause in re.split(r"[|•;!*]|\.\s", text):
        for match in _SEWER.finditer(clause):
            before = clause[max(0, match.start() - 35):match.start()]
            after = clause[match.end():match.end() + 60]
            quote = (before + match.group() + after).strip(" ,-–")
            if _ABSENT_BEFORE.search(before) or _ABSENT_AFTER.search(after):
                return "no", quote
            if _PLANNED.search(before) or _PLANNED.search(after):
                return "planned", quote
            confirmed = confirmed or quote

    media = media or []
    if "sewage" in media:
        return "yes", confirmed or "zaznaczona w polu „Media”"
    tank = _NO_SEWER.search(text)
    if tank or "cesspool" in media:
        return "no", tank.group() if tank else "szambo"
    return ("yes", confirmed) if confirmed else ("unknown", "")


_SEWAGE_REASONS = {
    "no": "brak kanalizacji",
    "planned": "kanalizacja dopiero planowana",
    "unknown": "ogłoszenie nie mówi o kanalizacji",
}


def rejection(
    property_type: str,
    area: Optional[int],
    footprint_m2: Optional[int],
    sewage_status: Optional[str] = None,
) -> Optional[str]:
    """Why a listing misses the criteria, or None if it should be sent."""
    if property_type == "dzialka":
        if config.MIN_PLOT_AREA_M2 and area and area < config.MIN_PLOT_AREA_M2:
            return f"działka {area} m² < {config.MIN_PLOT_AREA_M2} m²"
        if config.REQUIRE_SEWAGE and not (sewage_status == "unknown" and config.SEND_IF_SEWAGE_UNKNOWN):
            return _SEWAGE_REASONS.get(sewage_status)
        return None
    if config.MIN_FOOTPRINT_M2 and footprint_m2 and footprint_m2 < config.MIN_FOOTPRINT_M2:
        return f"podstawa {footprint_m2} m² < {config.MIN_FOOTPRINT_M2} m²"
    if config.MIN_AREA_M2 and area and area < config.MIN_AREA_M2:
        return f"powierzchnia {area} m² < {config.MIN_AREA_M2} m²"
    return None
