"""验证实际站点组装路径，行情源由内存数据替代。"""
from datetime import datetime
from io import BytesIO
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import json
import tempfile
import publish
import trading
import collect
from test_market import fake_source


class PublicationTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.archive = root / "store" / "history"
        self.site = root / "out"
        self.clock = self.enterContext(patch.object(collect, "_clock"))
        self.enterContext(patch.dict("os.environ", {"MARKET_LIGHT": "0", "MARKET_XQ":"0"}))
        self.today = self.enterContext(patch.object(collect.market, "_today"))
        get = collect.market.collect
        self.calls = self.enterContext(patch.object(collect.market, "collect",
              side_effect=lambda day, now:get(day,now,fake_source())))
        self.at("2026-12-21 15:06")

    def at(self, ts):
        self.clock.return_value = datetime.fromisoformat(ts).replace(tzinfo=trading.SHANGHAI)
        self.today.return_value = ts[:10]

    def test_first_close_and_manual_rebuild(self):
        self.assertTrue(publish.assemble(self.archive, self.site))
        self.assertEqual([f.name for f in self.site.glob("*.html")], ["index.html"])
        self.assertFalse((self.site / "collect.py").exists())
        data = self.site / "data"
        self.assertEqual(json.loads((data / "index.json").read_text())["dates"],
                         ["2026-12-21","2026-12-18","2026-12-17"])
        self.assertEqual((data/"latest.json").read_bytes(),
                         (data/"history/2026-12-21.json").read_bytes())
        self.assertFalse(json.loads((data/"history/2026-12-18.json").read_text())["hots"]["lists"])
        self.assertEqual(len(json.loads((data/"latest.json").read_text())["hots"]["lists"]), 1)
        self.calls.reset_mock()
        with patch.object(publish, "urlopen", side_effect=lambda url,timeout: BytesIO(
                (data / url.split("/data/")[1]).read_bytes())) as reads:
            self.assertFalse(publish.assemble(self.archive,self.site.parent/"retry"))
            self.assertEqual(reads.call_count, 3)
            self.assertTrue(publish.assemble(self.archive,self.site.parent/"manual",manual=True))
            self.assertEqual(reads.call_count, 3)
        self.calls.assert_not_called()

    def test_retry_republishes_archive_when_pages_is_stale_or_unreachable(self):
        self.assertTrue(publish.assemble(self.archive, self.site))
        self.calls.reset_mock()
        self.at("2026-12-21 15:47")
        saved = (self.archive/"2026-12-21.json").read_bytes()
        cases = [[BytesIO(b"old")], [BytesIO(saved), BytesIO(b"old")],
                 [BytesIO(saved), BytesIO(saved), BytesIO(b'{"dates":[]}')], [TimeoutError()]]
        for i, responses in enumerate(cases):
            retry = self.site.parent / f"retry-{i}"
            with patch.object(publish, "urlopen", side_effect=responses):
                self.assertTrue(publish.assemble(self.archive, retry))
            self.assertEqual((retry/"data/latest.json").read_bytes(), saved)
            self.assertEqual((self.archive/"2026-12-21.json").read_bytes(), saved)
        self.calls.assert_not_called()

    def test_open_then_failure(self):
        self.at("2026-12-21 09:35")
        self.assertTrue(publish.assemble(self.archive, self.site))
        self.assertFalse((self.archive/"2026-12-21.json").exists())
        self.assertEqual(json.loads((self.site/"data/latest.json").read_text())["phase"],"intraday")
        self.at("2026-12-21 16:15")
        self.calls.side_effect=LookupError()
        with self.assertRaises(LookupError):
            publish.assemble(self.archive,self.site.parent/"failed")
        self.assertFalse((self.site.parent/"failed").exists())
        self.assertFalse((self.archive/"2026-12-21.json").exists())

    def test_skip(self):
        self.at("2026-12-19 10:00")
        self.assertFalse(publish.assemble(self.archive,self.site))
        self.assertFalse(self.site.exists())
        self.calls.assert_not_called()

    def test_untrusted_archive(self):
        self.archive.mkdir(parents=True)
        (self.archive/"2026-12-21.json").write_text('{"date":"2026-12-19"}')
        with self.assertRaises(ValueError):
            publish.assemble(self.archive,self.site,manual=True)
        self.assertFalse(self.site.exists())
