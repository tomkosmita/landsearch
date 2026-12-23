import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from scraper import summary
from scraper.notify import format_summary


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


class TestDue(unittest.TestCase):
    def test_18_warsaw_in_winter_and_summer(self):
        self.assertFalse(summary.is_due(utc(2026, 12, 23, 16, 59), None))
        self.assertTrue(summary.is_due(utc(2026, 12, 23, 17, 0), None))
        self.assertFalse(summary.is_due(utc(2026, 7, 1, 15, 59), None))
        self.assertTrue(summary.is_due(utc(2026, 7, 1, 16, 0), None))

    def test_once_a_day(self):
        sent = utc(2026, 12, 23, 17, 0)
        self.assertFalse(summary.is_due(utc(2026, 12, 23, 20, 0), sent))
        self.assertTrue(summary.is_due(utc(2026, 12, 24, 17, 0), sent))


class TestDailyRun(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stats, self.state = Path(tmp.name, "stats.json"), Path(tmp.name, "state.json")

    def run_at(self, now, ok=True, force=""):
        env = {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "c", "FORCE": force}
        with mock.patch.multiple(summary, STATS_FILE=self.stats, STATE_FILE=self.state,
                                 send_message=mock.DEFAULT) as m, mock.patch.dict("os.environ", env):
            m["send_message"].return_value = ok
            summary.main(now)
        return m["send_message"]

    def scan(self, now, sent):
        summary.record_scan({("olx", "dom"): 72, ("otodom", "dom"): 0}, sent, 1, self.stats, now)

    def test_sums_scans_since_last_summary(self):
        self.scan(utc(2026, 12, 23, 5), 4)
        self.scan(utc(2026, 12, 23, 13), 2)
        text = self.run_at(utc(2026, 12, 23, 17)).call_args.args[0]
        self.assertIn("Skany: 2", text)
        self.assertIn("Nowe/zmienione: 6", text)
        self.assertIn("OLX — domy: 72", text)
        self.assertIn("Otodom — domy: 0 ⚠️", text)
        self.run_at(utc(2026, 12, 23, 18)).assert_not_called()
        self.scan(utc(2026, 12, 23, 23), 1)
        self.assertIn("Nowe/zmienione: 1", self.run_at(utc(2026, 12, 24, 17)).call_args.args[0])

    def test_failed_send_is_retried(self):
        with self.assertRaises(SystemExit):
            self.run_at(utc(2026, 12, 23, 17), ok=False)
        self.assertEqual(self.run_at(utc(2026, 12, 23, 18)).call_count, 1)

    def test_manual_run_does_not_replace_the_daily_one(self):
        self.assertEqual(self.run_at(utc(2026, 12, 23, 9), force="true").call_count, 1)
        self.assertFalse(self.state.exists())

    def test_no_scans_is_reported(self):
        self.assertIn("nie było żadnego skanu", format_summary([]))

    def test_old_scans_are_dropped(self):
        self.scan(utc(2026, 12, 1), 1)
        self.scan(utc(2026, 12, 23), 1)
        self.assertEqual(len(json.loads(self.stats.read_text())), 1)


if __name__ == "__main__":
    unittest.main()
