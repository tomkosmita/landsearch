"""Checks that the portals cannot do for us: a house's footprint, condition and
connections, a plot's sewerage.

Footprint: read it from the ad when stated, otherwise estimate it.

Neither portal has a footprint field, so most ads only give floor area and the
number of storeys. An ad with too little data is let through, not dropped.
"""

import html
import re
from typing import Any, Dict, List, Optional, Tuple

from scraper import config

# Usable floor area of one storey / footprint (walls, stairs). Three ads that
# stated both (2026-12) gave 0.69, 0.78 and 0.87.
USABLE_SHARE = 0.8
# An estimate only rules a house out if it is too small even at the lowest of them.
ESTIMATE_MARGIN = USABLE_SHARE / 0.69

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


def _plain(text: str) -> str:
    """Strip HTML, keeping block boundaries as "|"."""
    text = re.sub(r"</?(?:p|br|li|ul|ol|div)\b[^>]*>", " | ", text or "", flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))


# "do remontu", "wymaga generalnego remontu", but not "nie wymaga remontu"
_RENOVATION = re.compile(
    r"(?<!nie )\b(?:do|wymaga\w*)\s+(?:\w+\s+){0,2}?(?:remontu|modernizacji|renowacji)\b",
    re.IGNORECASE,
)


def renovation(text: str, condition: Optional[str] = None) -> Tuple[str, str]:
    """Is the house to be renovated? Return ("yes" | "no", quote).

    `condition` is Otodom's construction status. The description is read as well,
    because some sellers tick "ready to use" and then write "wymaga remontu".
    """
    text = _plain(text)
    match = _RENOVATION.search(text)
    if match:
        # Up to 40 characters around it, whole words, from the same paragraph.
        before = re.search(r"(?:^|(?<=\s))[^|]{0,40}$", text[:match.start()]).group()
        after = re.match(r"[^|]{0,40}(?=\s|$)|", text[match.end():]).group()
        return "yes", (before + match.group() + after).strip(" ,-–")
    if condition == "to_renovation":
        return "yes", "stan „do remontu” zaznaczony w ogłoszeniu"
    return "no", ""


_NOT_CONNECTED = r"(?:w drodze|w ulicy|w granicy|przy granicy|przy działce|do podłączenia|do przyłączenia)"
_CONNECTIONS = {
    "water": ("woda", r"(?<!-)\bwod[aęyo]\b|\bwodoci\w+|\bwodn[aąeo]\b"),
    "electricity": ("prąd", r"\bprąd\w*|\belektryczn\w+|\benergi\w+ elektr\w+"),
}


def connections(text: str, media: Optional[List[str]] = None) -> Tuple[str, List[str]]:
    """Are water and electricity connected? Return (status, names the ad does not confirm).

    A tick missing from the media field proves nothing, so only an explicit
    "brak wody" or "woda w drodze" counts as "no".
    """
    text = _plain(text)
    unconfirmed = []
    for key, (name, words) in _CONNECTIONS.items():
        if re.search(
            rf"\b(?:brak|bez)\s+(?:{words})|(?:{words}|\bmedia\b)[^,.;|]{{0,25}}\b{_NOT_CONNECTED}",
            text, re.IGNORECASE,
        ):
            return "no", []
        if key not in (media or []) and not re.search(words, text, re.IGNORECASE):
            unconfirmed.append(name)
    return ("unknown" if unconfirmed else "yes"), unconfirmed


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
    text = _plain(text)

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


def house_sewage(text: str, media: Optional[List[str]] = None) -> Tuple[str, str]:
    """Like sewage(), but the house itself must be connected, not just near a sewer."""
    status, quote = sewage(text, media)
    if status == "yes" and "sewage" not in (media or []):
        if re.search(rf"{_NOT_CONNECTED}|możliwość|w pobliżu|w odległości|\bok\.? \d", quote, re.IGNORECASE):
            return "nearby", quote
        if re.search(r"instalac\w+ (?:\w+[, i]+){0,3}kanaliz", quote, re.IGNORECASE):
            return "unknown", ""  # pipes inside the house say nothing about the sewer
    return status, quote


_SEWAGE_REASONS = {
    "nearby": "kanalizacja niepodłączona",
    "no": "szambo lub brak kanalizacji",
    "planned": "kanalizacja dopiero planowana",
    "unknown": "ogłoszenie nie mówi o kanalizacji",
}


def rejection(item: Dict[str, Any]) -> Optional[str]:
    """Why a listing misses the criteria, or None if it should be sent.

    Takes a snapshot (seen.make_snapshot), so stored listings can be judged again
    after the criteria change. A field that was never checked rules nothing out.
    """
    area = item.get("area")
    if item.get("type") == "dzialka":
        status = item.get("sewage")
        if config.MIN_PLOT_AREA_M2 and area and area < config.MIN_PLOT_AREA_M2:
            return f"działka {area} m² < {config.MIN_PLOT_AREA_M2} m²"
        if config.REQUIRE_SEWAGE and not (status == "unknown" and config.SEND_IF_SEWAGE_UNKNOWN):
            return _SEWAGE_REASONS.get(status)
        return None

    if config.LIMIT_TO_AREA and item.get("place") == "out":
        return "poza obszarem z map"
    price = item.get("price")
    if config.MAX_HOUSE_PRICE and price and price > config.MAX_HOUSE_PRICE:
        return f"cena {price} zł > {config.MAX_HOUSE_PRICE} zł"
    size = item.get("footprint")
    if config.MIN_FOOTPRINT_M2 and size:
        largest = size if item.get("footprint_stated") else size * ESTIMATE_MARGIN
        if largest < config.MIN_FOOTPRINT_M2:
            return f"podstawa {size} m² < {config.MIN_FOOTPRINT_M2} m²"
    if config.MIN_AREA_M2 and area and area < config.MIN_AREA_M2:
        return f"powierzchnia {area} m² < {config.MIN_AREA_M2} m²"
    if config.REQUIRE_RENOVATION and item.get("renovation") == "no":
        return "dom nie jest do remontu"
    if config.REQUIRE_CONNECTIONS:
        if item.get("connections") == "no":
            return "woda lub prąd niepodłączone"
        status = item.get("sewage")
        if status not in (None, "yes", "unknown"):
            return _SEWAGE_REASONS[status]
        if "unknown" in (item.get("connections"), status) and not config.SEND_IF_CONNECTIONS_UNKNOWN:
            return "ogłoszenie nie potwierdza mediów"
    return None
