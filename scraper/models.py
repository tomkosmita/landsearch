from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Listing:
    id: str
    title: str
    url: str
    location: str
    source: str
    price: Optional[int] = None
    area: Optional[int] = None
    utilities: dict = field(default_factory=dict)
    property_type: str = "dzialka"  # "dzialka" | "dom"
    otodom_id: Optional[str] = None  # "ID4abc" — same ad on Otodom and cross-posted to OLX
    place: Optional[str] = None  # houses: "in" | "out" | "unclear" against scraper/area.py
    storeys: Optional[int] = None
    description: str = ""
    footprint: Optional[int] = None  # m²
    footprint_stated: bool = False  # True: given in the ad, False: estimated
    renovation: Optional[str] = None  # houses: "yes" | "no"; None = not checked
    renovation_quote: str = ""  # the part of the ad that says so
    connections: Optional[str] = None  # houses: "yes" | "no" | "unknown"; None = not checked
    unconfirmed: List[str] = field(default_factory=list)  # connections the ad does not mention
    sewage: Optional[str] = None  # "yes" | "no" | "planned" | "nearby" (houses) | "unknown"; None = not checked
    sewage_quote: str = ""  # the part of the ad that says so
