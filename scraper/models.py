from dataclasses import dataclass, field
from typing import Optional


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
    storeys: Optional[int] = None
    description: str = ""
    footprint: Optional[int] = None  # m²
    footprint_stated: bool = False  # True: given in the ad, False: estimated
    sewage: Optional[str] = None  # plots: "yes" | "no" | "planned" | "unknown"; None = not checked
    sewage_quote: str = ""  # the part of the ad that says so
