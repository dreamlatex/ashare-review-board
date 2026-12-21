"""采集命令的离线回归测试。全部输出使用临时目录。"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import collect as c
else:
    import collect as c


def fake(day, current):
    return {"date": day, "limit": {"date": day, "items": [{"code": "SZ000021"}]},
            "hots": {"lists": [{"key": "xq_tweet"}] if current else [], "plates": []},
            "warnings": []}


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.tmp / "private"
        self.clock = self.enterContext(patch.object(c, "_clock"))
        self.fetch = self.enterContext(patch.object(c.market, "collect", side_effect=fake))
        self.at("2026-12-18 10:05")

    def at(self, timestamp):
        self.clock.return_value = datetime.fromisoformat(timestamp).replace(tzinfo=c.trading.SHANGHAI)

    def read(self, file="latest.json"):
        return json.loads((self.out / file).read_text(encoding="utf-8"))

    def test_intraday(self):
        c.run_once(self.out)
        s = self.read()
        self.assertEqual(self.read("index.json"), {"dates": []})
        self.assertEqual((s["version"], s["phase"], s["capturedAt"]),
                         (1, "intraday", "2026-12-18T10:05:00+08:00"))
        self.assertEqual(s["hots"]["date"], s["date"])
        self.assertIn("雪球", s["source"])
        self.assertFalse(list((self.out / "history").glob("*.json")))

    def test_close_and_next_session(self):
        self.at("2026-12-18 15:06")
        c.run_once(self.out)
        first = self.read()
        self.assertEqual(first["phase"], "close")
        self.assertEqual(self.read("history/2026-12-18.json"), first)
        self.at("2026-12-19 09:50")
        self.assertIsNone(c.run_once(self.out))
        c.run_once(self.out, manual=True)
        self.assertEqual(self.fetch.call_count, 1)
        self.assertEqual(self.read(), first)
        self.at("2026-12-21 16:30")
        c.run_once(self.out)
        self.assertEqual(self.read("index.json")["dates"], ["2026-12-21", "2026-12-18"])
        self.assertEqual(self.read("history/2026-12-18.json"), first)

    def test_preopen_manual(self):
        self.at("2026-12-21 09:20")
        self.assertIsNone(c.run_once(self.out))
        self.assertFalse(self.out.exists())
        c.run_once(self.out, manual=True)
        self.fetch.assert_called_once_with("2026-12-18", False)
        self.assertEqual(self.read()["hots"]["lists"], [])

    def test_unavailable_primary_or_bad_day(self):
        c.run_once(self.out)
        before = self.read()
        self.at("2026-12-18 15:20")
        self.fetch.side_effect = LookupError("主池无结果")
        with self.assertRaises(LookupError):
            c.run_once(self.out)
        self.fetch.side_effect = None
        for kind in ("missing", "cross", "demo", "nan"):
            snap = fake("2026-12-18", True)
            if kind == "missing":
                snap["limit"]["items"] = []
            elif kind == "cross":
                snap["hots"]["date"] = "2026-12-17"
            elif kind == "demo":
                snap["demo"] = True
            else:
                snap["limit"]["items"][0]["pct"] = float("nan")
            self.fetch.return_value = snap
            with self.assertRaises(ValueError):
                c.run_once(self.out)
        self.assertEqual(self.read(), before)
        self.assertEqual(self.read("index.json"), {"dates": []})

    def test_midnight(self):
        start = datetime(2026, 12, 18, 23, 59, tzinfo=c.trading.SHANGHAI)
        self.clock.side_effect = [start, start, start.replace(day=19, hour=0)]
        with self.assertRaises(ValueError):
            c.run_once(self.out, manual=True)
        self.assertFalse(self.out.exists())

    def test_project_rejected(self):
        for p in (c.PROJECT, c.PROJECT / "docs" / "data", c.PROJECT / "docs/../x"):
            with self.assertRaises(ValueError):
                c.run_once(p)
        self.fetch.assert_not_called()

    def test_links_rejected(self):
        try:
            (self.tmp / "link").symlink_to(c.PROJECT, target_is_directory=True)
        except OSError:
            self.skipTest("此平台不允许创建符号链接")
        with self.assertRaises(ValueError):
            c.run_once(self.tmp / "link" / "docs")
        self.out.mkdir()
        (self.out / "history").symlink_to(c.PROJECT, target_is_directory=True)
        with self.assertRaises(ValueError):
            c.run_once(self.out)
        self.fetch.assert_not_called()

    def test_atomic(self):
        target = self.tmp / "file.json"
        target.write_text("old")
        with patch.object(c.os, "replace", side_effect=OSError("模拟写入失败")):
            with self.assertRaises(OSError):
                c._write(target, "new")
        self.assertEqual(target.read_text(), "old")
        self.assertEqual(list(self.tmp.iterdir()), [target])

    def test_watch(self):
        options = ["--output", str(self.out), "--watch"]
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit):
                c.main(options + ["4"])
            with patch.object(c.time, "sleep", side_effect=KeyboardInterrupt) as sleep:
                self.assertEqual(c.main(options), 0)
            self.assertAlmostEqual(sleep.call_args.args[0], 600, delta=3)


if __name__ == "__main__":
    unittest.main()
