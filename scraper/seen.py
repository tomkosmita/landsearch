import json
import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

SEEN_FILE = Path("data/seen_ids.json")

Snapshot = Dict[str, Any]  # {price, area, type} + footprint/otodom_id when known


def load_seen(path: Path = SEEN_FILE) -> Dict[str, Snapshot]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text())
        if isinstance(data, list):
            # migrate from old format (plain list of IDs)
            return {id_: {} for id_ in data}
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, ValueError):
        pass
    return {}


def save_seen(seen: Dict[str, Snapshot], path: Path = SEEN_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(seen, ensure_ascii=False, indent=2))


class SeenIndex:
    """Find the stored entry for a listing, including the same ad under another ID.

    An Otodom ad cross-posted to OLX has a numeric ID on Otodom; on OLX it used to
    be stored under its whole slug, which changes whenever the title is edited.
    """

    def __init__(self, seen: Dict[str, Snapshot]) -> None:
        self._seen = seen
        self._by_otodom_id: Dict[str, str] = {}
        for key, snapshot in seen.items():
            match = re.search(r"-(ID\w+)$", key)
            otodom_id = snapshot.get("otodom_id") or (match.group(1) if match else None)
            if otodom_id:
                self._by_otodom_id[otodom_id] = key  # last wins: the newest title

    def key_for(self, listing) -> str:
        if listing.id in self._seen:
            return listing.id
        return self._by_otodom_id.get(listing.otodom_id, listing.id)


def refresh(old: Snapshot, new: Snapshot) -> Snapshot:
    """Fill in newly known fields without losing the ones missing this time."""
    return {**old, **{k: v for k, v in new.items() if v is not None}}


def make_snapshot(listing) -> Snapshot:
    snapshot = {
        "price": listing.price,
        "area": listing.area,
        "type": getattr(listing, "property_type", "dzialka"),
    }
    for field in ("place", "footprint", "footprint_stated", "renovation", "connections", "sewage", "otodom_id"):
        if getattr(listing, field, None):
            snapshot[field] = getattr(listing, field)
    return snapshot


def get_changes(
    old: Snapshot,
    new: Snapshot,
    fields: Tuple[str, ...] = ("price", "area"),
) -> Dict[str, Tuple[Optional[int], Optional[int]]]:
    """Return {field: (old_value, new_value)} for fields that changed."""
    changes = {}
    for key in fields:
        old_val = old.get(key)
        new_val = new.get(key)
        # OLX entries used to be stored without an area; filling it in is not a change.
        if key == "area" and old_val is None:
            continue
        # Not given this time (BIP lists have no price; the detail page does).
        if new_val is None:
            continue
        if old_val != new_val and not (old_val is None and old == {}):
            changes[key] = (old_val, new_val)
    return changes
