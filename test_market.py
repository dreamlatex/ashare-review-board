"""Run in the project folder with python -m unittest test_market."""
import json
import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

if __package__:
    from . import market
else:
    import market

DAY = "2026-12-18"


def fake_source():
    api = Mock()
    frame = Mock()
    frame.to_dict.return_value = [{
        "代码": 21, "名称": "样例甲", "涨跌幅": 9.97, "最新价": 12.8, "封板资金": 320000000,
        "总市值": 12300000000, "流通市值": 4560000000, "首次封板时间": "092500",
        "最后封板时间": "14:05:31", "连板数": 2, "涨停统计": "10/6", "炸板次数": 3, "所属行业": "测试",
    }, {"代码": "688001.SH", "名称": "样例乙", "涨跌幅": "20.03%", "最新价": 20,
        "封板资金": 0, "总市值": 1000000000, "流通市值": 400000000, "首次封板时间": 92500,
        "最后封板时间": "092500", "连板数": 1, "涨停统计": "1/1", "炸板次数": 0}]
    api.stock_zt_pool_em.return_value = frame
    api.stock_zt_pool_zbgc_em.return_value = [{"代码": "000011"}, {"代码": "SZ000011"}]
    api.stock_zt_pool_dtgc_em.return_value = [{"代码": "600998"}]
    api.stock_hot_rank_em.return_value = [
        {"当前排名": 2, "代码": "SH688001", "股票名称": "样例乙", "涨跌幅": 20.03},
        {"当前排名": 1, "代码": "SZ000021", "股票名称": "样例甲", "涨跌幅": 9.97}]
    api.stock_hot_tweet_xq.return_value = [{"股票代码": "SZ000021", "股票简称": "样例甲", "关注": 1000}]
    api.stock_board_concept_name_em.return_value = [
        {"板块代码": f"BK{i:04}", "板块名称": f"概念{i}", "涨跌幅": i / 2}
        for i in range(1, 17)]
    api.stock_board_concept_cons_em.return_value = [{"代码": "000021"}]
    return api


class MarketTest(unittest.TestCase):
    def setUp(self):
        self.api = fake_source()
        self.today = self.enterContext(patch.object(market, "_today", return_value=DAY))
        self.enterContext(patch.dict(os.environ, {"MARKET_XQ": "0", "MARKET_LIGHT": "0"}))
        self.enterContext(patch.object(market.time, "sleep"))

    def get(self, day=DAY, current=True):
        data = market.collect(day, current, self.api)
        json.dumps(data, allow_nan=False, ensure_ascii=False)
        return data

    def test_stop_at_quota(self):
        class Push2RateLimitError(OSError):
            pass
        for err in [Push2RateLimitError(), OSError()]:
            if type(err) is OSError:
                err.response = Mock(status_code=429)
            src = Mock(side_effect=err)
            with self.assertRaises(OSError):
                market._records(src, retry=True)
            src.assert_called_once()

    def test_snapshot(self):
        data = self.get()
        for name in ("stock_zt_pool_em", "stock_zt_pool_dtgc_em", "stock_zt_pool_zbgc_em"):
            getattr(self.api, name).assert_called_once_with(date="20261218")
        limit, hot = data["limit"], data["hots"]
        a, b = limit["items"]
        self.assertEqual((a["code"], a["firstTime"], a["lastTime"]), ("SZ000021", "09:25:00", "14:05:31"))
        self.assertEqual((a["totalCap"], a["circCap"], a["sealAmt"]), (123, 45.6, 3.2))
        self.assertEqual((a["boardText"], a["stat"], a["openCount"]), ("2连板", "10天6板", 3))
        self.assertEqual((b["code"], b["pct"], b["boardText"], b["sealAmt"]), ("SH688001", 20.03, "首板", 0))
        self.assertEqual((limit["brokenCount"], limit["floorCount"], limit["floorCodes"]), (1, 1, ["SH600998"]))
        self.assertEqual(len(hot["lists"]), 1)
        self.assertEqual(hot["lists"][0]["items"][0]["code"], "SZ000021")
        self.assertEqual(hot["lists"][0]["weight"], 1.0)
        self.api.stock_hot_tweet_xq.assert_not_called()
        self.assertEqual(len(hot["plates"]), 12)
        self.assertEqual(hot["plates"][0]["tag"], "1家涨停")
        self.assertNotIn("tag", hot["plates"][5])
        self.assertEqual(a["concepts"][0], {"name": "概念16", "pct": 8.0})
        self.assertEqual(len(a["concepts"]), 5)
        self.assertEqual(b["concepts"], [])
        self.assertEqual(self.api.stock_board_concept_cons_em.call_count, 5)

    def test_historical_never_reads_current_boards(self):
        os.environ["MARKET_XQ"] = "1"
        for day, current in [("2026-12-17", True), (DAY, False)]:
            d = self.get(day, current)
            self.assertEqual(d["hots"], {"lists": [], "plates": []})
            self.assertEqual(d["date"], day)
        self.api.stock_hot_rank_em.assert_not_called()
        self.api.stock_hot_tweet_xq.assert_not_called()
        self.api.stock_board_concept_name_em.assert_not_called()

    def test_midnight_discards_undated_data(self):
        self.today.side_effect = [DAY, DAY, "2026-12-19"]
        d = self.get()
        self.assertEqual(d["hots"], {"lists": [], "plates": []})
        self.assertEqual(d["limit"]["items"][0]["concepts"], [])

    def test_dates(self):
        for day in ("2026-12-19", "20261218", "2026-02-30"):
            with self.assertRaises(ValueError):
                self.get(day)
        self.api.stock_zt_pool_em.assert_not_called()
        self.api.stock_zt_pool_em.return_value.to_dict.return_value[0]["交易日期"] = "20261217"
        with self.assertRaises(ValueError):
            self.get()

    def test_empty_primary_aborts(self):
        self.api.stock_zt_pool_em.return_value = []
        with self.assertRaises(LookupError):
            self.get()
        self.api.stock_hot_rank_em.assert_not_called()

    def test_bad_primary_aborts(self):
        rows = self.api.stock_zt_pool_em.return_value.to_dict.return_value
        rows[0]["代码"] = "SH688001"
        with self.assertRaises(ValueError):
            self.get()
        rows[0]["代码"] = "INVALID"
        with self.assertRaises(ValueError):
            self.get()

    def test_failures_not_zero_or_leaked(self):
        self.api.stock_zt_pool_dtgc_em.return_value = []
        self.api.stock_zt_pool_zbgc_em.side_effect = OSError("private service URL")
        self.api.stock_hot_rank_em.side_effect = KeyError("unexpected")
        self.api.stock_board_concept_name_em.side_effect = ValueError("error")
        data = self.get()
        self.assertIsNone(data["limit"]["brokenCount"])
        self.assertIsNone(data["limit"]["floorCount"])
        self.assertIsNone(data["limit"]["floorCodes"])
        self.assertEqual(data["hots"], {"lists": [], "plates": []})
        self.assertNotIn("private", str(data))
        self.assertEqual(self.api.stock_zt_pool_zbgc_em.call_count, 2)

    def test_uncertain_data(self):
        row = self.api.stock_zt_pool_em.return_value.to_dict.return_value[0]
        row.update({"总市值": float("nan"), "封板资金": float("inf"), "首次封板时间": "999999",
                    "炸板次数": -1, "连板数": "", "涨跌幅": None})
        self.api.stock_zt_pool_dtgc_em.return_value = [{"代码": "SZ000021"}]
        self.api.stock_hot_rank_em.return_value[0]["当前排名"] = 3
        data = self.get()
        self.assertIsNone(data["limit"]["floorCount"])
        self.assertEqual(data["hots"]["lists"], [])
        item = data["limit"]["items"][0]
        for key in ("sealAmt", "totalCap", "openCount", "boards", "pct"):
            self.assertIsNone(item[key])
        self.assertEqual(item["firstTime"], "—")

    def test_optional_xq(self):
        os.environ["MARKET_XQ"] = "1"
        em, xq = self.get()["hots"]["lists"]
        self.assertEqual((em["weight"], xq["weight"]), (0.8, 0.2))
        self.assertEqual(xq["key"], "xq_tweet")
        self.assertIsNone(xq["items"][0]["pct"])

    def test_requests_limited_and_restored(self):
        class FakeAdapter:
            def send(self, request, **kwargs):
                return kwargs

        module = types.ModuleType("requests.adapters")
        module.HTTPAdapter = FakeAdapter
        original = FakeAdapter.send
        with patch.dict(sys.modules, {"requests.adapters": module}):
            with market._bounded_requests():
                for _ in range(48):
                    self.assertEqual(FakeAdapter().send(None)["timeout"], (4.0, 10.0))
                with self.assertRaises(TimeoutError):
                    FakeAdapter().send(None)
            self.assertIs(FakeAdapter.send, original)


if __name__ == "__main__":
    unittest.main()
