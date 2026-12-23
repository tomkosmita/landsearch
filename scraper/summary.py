"""One Telegram summary a day, at 18:00 Warsaw time.

Every scan appends its result to data/scan_stats.json. This module sums up the
scans since the previous summary. The two state files are separate because the
scan and the summary run in different workflows and may push at the same time.

    python -m scraper.summary          # sends if due and not sent today
    FORCE=true python -m scraper.summary  # sends now, does not count as today's
"""

import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from scraper.notify import format_summary, send_message

logger = logging.getLogger(__name__)

STATS_FILE = Path("data/scan_stats.json")
STATE_FILE = Path("data/summary_state.json")
TIMEZONE = ZoneInfo("Europe/Warsaw")
SUMMARY_HOUR = 18
KEEP_DAYS = 7


def _load(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return default


def record_scan(
    source_counts: Dict[Tuple[str, str], int],
    sent: int,
    rejected: int,
    path: Path = STATS_FILE,
    now: Optional[datetime] = None,
) -> None:
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=KEEP_DAYS)
    scans = [s for s in _load(path, []) if datetime.fromisoformat(s["at"]) > cutoff]
    scans.append({
        "at": now.isoformat(timespec="seconds"),
        "sent": sent,
        "rejected": rejected,
        "counts": [[source, kind, count] for (source, kind), count in source_counts.items()],
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(scans, ensure_ascii=False, indent=2))


def is_due(now: datetime, last_sent: Optional[datetime]) -> bool:
    local = now.astimezone(TIMEZONE)
    if local.hour < SUMMARY_HOUR:
        return False
    return last_sent is None or last_sent.astimezone(TIMEZONE).date() < local.date()


def scans_since(scans: List[dict], last_sent: Optional[datetime], now: datetime) -> List[dict]:
    since = last_sent or now - timedelta(days=1)
    return [s for s in scans if datetime.fromisoformat(s["at"]) > since]


def main(now: Optional[datetime] = None) -> None:
    now = now or datetime.now(timezone.utc)
    force = os.environ.get("FORCE", "").lower() == "true"
    stored = _load(STATE_FILE, {}).get("last_sent")
    last_sent = datetime.fromisoformat(stored) if stored else None
    if not force and not is_due(now, last_sent):
        logger.info("Summary not due (last sent: %s)", stored)
        return

    text = format_summary(scans_since(_load(STATS_FILE, []), last_sent, now))
    if not send_message(text, os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]):
        logger.error("Summary was not delivered")
        sys.exit(1)  # state untouched, so the next scheduled run tries again
    if not force:
        STATE_FILE.write_text(json.dumps({"last_sent": now.isoformat(timespec="seconds")}))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    main()
