"""离线测试，2027 年日期仅是模拟日历。"""
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

if __package__:
    from .trading import SHANGHAI, plan
else:
    from trading import SHANGHAI, plan


def run_at(day, time, **kwargs):
    return plan(datetime.fromisoformat(f"{day}T{time}").replace(tzinfo=SHANGHAI), **kwargs)


class TradingTest(unittest.TestCase):
    def test_utc_and_naive(self):
        self.assertEqual(plan(datetime(2026, 12, 21, 1, 30, tzinfo=timezone.utc)),
                         ("2026-12-21", "intraday", True))
        with self.assertRaises(ValueError):
            plan(datetime(2026, 12, 21, 9, 30))

    def test_scheduled(self):
        day = "2026-12-21"
        for t in ["09:29", "11:41", "12:59", "15:00", "15:04", "18:00", "23:00"]:
            self.assertIsNone(run_at(day, t), t)
        for t in ["09:30", "11:40:59", "13:00", "14:59"]:
            self.assertEqual(run_at(day, t), (day, "intraday", True), t)
        for t in ["15:05", "17:59"]:
            self.assertEqual(run_at(day, t), (day, "close", True), t)

    def test_manual(self):
        day = "2026-12-21"
        for t in ["11:43", "12:59", "15:00", "15:04"]:
            self.assertEqual(run_at(day, t, manual=True), (day, "intraday", True))
        self.assertEqual(run_at(day, "18:00", manual=True), (day, "close", True))
        self.assertEqual(run_at(day, "09:29", manual=True), ("2026-12-18", "close", False))

    def test_closures(self):
        for d, prev in [("01-02", "2025-12-31"), ("02-23", "2026-02-13"),
                        ("04-06", "2026-04-03"), ("05-05", "2026-04-30"),
                        ("06-19", "2026-06-18"), ("09-25", "2026-09-24"),
                        ("10-07", "2026-09-30"), ("10-10", "2026-10-09")]:
            self.assertIsNone(run_at("2026-"+d, "10:00"))
            self.assertEqual(run_at("2026-"+d, "10:00", manual=True), (prev, "close", False))

    def test_external(self):
        calls = Mock(return_value=[{"trade_date": "2027-01-04"}, {"trade_date": "2027-01-06"}])
        ak = SimpleNamespace(calendar_trade_date_hist_sina=calls)
        self.assertIsNone(run_at("2027-01-05", "10:00", ak=ak))
        calls.assert_called_once_with()
        self.assertEqual(run_at("2027-01-05", "10:00", manual=True, ak=ak),
                         ("2027-01-04", "close", False))
        self.assertEqual(calls.call_count, 2)
        legacy = SimpleNamespace(tool_trade_date_hist_sina=calls)
        self.assertEqual(run_at("2027-01-06", "10:00", ak=legacy),
                         ("2027-01-06", "intraday", True))

    def test_calendar_fail_closed(self):
        for rows in [[], [{}], [{"trade_date": "2026-12-31"}], [{"trade_date": "2027-01-08"}]]:
            ak = SimpleNamespace(calendar_trade_date_hist_sina=lambda: rows)
            with self.assertRaises(RuntimeError):
                run_at("2027-01-06", "10:00", ak=ak)


if __name__ == "__main__":
    unittest.main()
