"""Where we look for houses: the area of the two postal-code maps from the user.

Ads hardly ever give a postal code, so the maps were turned into an outline by
matching their place labels to known coordinates (accurate to about 400 m).
Codes on the maps: 54-007, 54-010, 54-020, 54-067, 54-074, 54-078, 54-079,
54-101, 54-105, 54-115, 54-530, 51-003, 51-051, 51-052, 51-180, 51-188 and, in
short form, 54-0, 54-1, 54-5, 51-0 (only the part visible on the maps).
"""

from typing import List, Optional, Tuple
from urllib.parse import quote

# (lat, lon): the west map (Leśnica, Żerniki) joined with the north map
# (Maślice, Świniary, Widawa).
OUTLINE: List[Tuple[float, float]] = [
    (51.1923, 16.7998), (51.1923, 16.8986), (51.2010, 16.8986), (51.2010, 17.0508),
    (51.1373, 17.0508), (51.1373, 16.9367), (51.1089, 16.9367), (51.1089, 16.7998),
]

# The outline also covers villages with other codes (55-xxx: Wilkszyn, Gałów,
# Krępice...). Besides Wrocław, only these use a code from the maps (51-180).
VILLAGES = {"Psary", "Szymanów", "Krzyżanowice"}
# Wrocław districts that reach into the outline.
DISTRICTS = {"Fabryczna", "Psie Pole"}
_ALL_DISTRICTS = DISTRICTS | {"Krzyki", "Stare Miasto", "Śródmieście"}


def contains(lat: float, lon: float) -> bool:
    inside = False
    for (lat1, lon1), (lat2, lon2) in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]):
        if (lon1 > lon) != (lon2 > lon) and lat < (lat2 - lat1) * (lon - lon1) / (lon2 - lon1) + lat1:
            inside = not inside
    return inside


def place(location: str, lat: Optional[float] = None, lon: Optional[float] = None, exact: bool = True) -> str:
    """Return "in", "out" or "unclear" (the ad names only the city or a district).

    `location` is a comma-separated list of place names. Without coordinates the
    names alone can rule a listing out, but not in.
    """
    names = {part.strip() for part in location.split(",")}
    if "Wrocław" not in names and not names & VILLAGES:
        return "out"
    if names & _ALL_DISTRICTS and not names & DISTRICTS:
        return "out"
    # "Wrocław" or "Wrocław, Fabryczna" comes with the coordinates of its centre.
    if lat is None or lon is None or not exact:
        return "unclear"
    return "in" if contains(lat, lon) else "out"


def _polyline(points: List[Tuple[float, float]]) -> str:
    """Google encoded polyline, the format of Otodom's `geometry` parameter."""
    out, previous = "", (0, 0)
    for point in points:
        current = tuple(round(value * 1e5) for value in point)
        for new, old in zip(current, previous):
            value = (new - old) << 1
            value = ~value if new < old else value
            while value >= 0x20:
                out += chr((0x20 | (value & 0x1F)) + 63)
                value >>= 5
            out += chr(value + 63)
        previous = current
    return out


def otodom_params() -> str:
    lats, lons = zip(*OUTLINE)
    bounds = f"{max(lons)},{max(lats)},{min(lons)},{min(lats)}"
    return f"&mapBounds={quote(bounds, safe='')}&geometry={quote(_polyline(OUTLINE + OUTLINE[:1]), safe='')}"
