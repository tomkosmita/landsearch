"""House footprint: read it from the ad when stated, otherwise estimate it.

Neither portal has a footprint field, so most ads only give floor area and the
number of storeys. An ad with too little data is let through, not dropped.
"""

import re
from typing import Optional, Tuple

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


def rejection(property_type: str, area: Optional[int], footprint_m2: Optional[int]) -> Optional[str]:
    """Why a listing misses the criteria, or None if it should be sent."""
    if property_type != "dom":
        return None
    if config.MIN_FOOTPRINT_M2 and footprint_m2 and footprint_m2 < config.MIN_FOOTPRINT_M2:
        return f"podstawa {footprint_m2} m² < {config.MIN_FOOTPRINT_M2} m²"
    if config.MIN_AREA_M2 and area and area < config.MIN_AREA_M2:
        return f"powierzchnia {area} m² < {config.MIN_AREA_M2} m²"
    return None
