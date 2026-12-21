"""离线验证轻量榜单，不访问网络。"""
import unittest
from unittest.mock import Mock, patch
if __package__:
    from . import fallback as f
else:
    import fallback as f

DAY = "2026-12-18"


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(f.market, "_today", return_value=DAY))
        self.api = Mock()
        self.http = Mock()
        self.enterContext(patch.dict("sys.modules", {"requests": self.http}))
        self.http.post.return_value.status_code = self.http.get.return_value.status_code = 200
        self.rows = self.http.post.return_value.json
        self.rows.return_value = {"data": [
            {"sc": "SZ000001", "rk": 2}, {"sc": "SH600001", "rk": "1"},
            {"sc": "SZ000003", "rk": 3, "stockName": "样例丙"}]}
        self.pool = {"SH600001": {"name": "样例甲", "pct": 10.03}}

    def rank(self):
        return f.rank_only(self.api, DAY, self.pool)

    def test_rank(self):
        self.api.stock_info_a_code_name.return_value = [{"code": 1, "name": "样例乙"}]
        result = self.rank()
        self.assertEqual([x["name"] for x in result["items"]], ["样例甲", "样例乙", "样例丙"])
        self.assertEqual([x["pct"] for x in result["items"]], [10.03, None, None])
        self.http.post.assert_called_once()
        self.http.get.assert_not_called()
        self.api.stock_info_a_code_name.assert_called_once()

    def test_missing_names(self):
        self.api.stock_info_a_code_name.side_effect = ValueError()
        self.assertEqual(self.rank()["items"][1]["name"], "SZ000001")

    def test_invalid(self):
        for sample in ([], [{"sc":"SZ000001","rk":2}],
                       [{"sc":"SZ000001","rk":1},{"sc":"SZ000001","rk":2}],
                       [{"sc":"SZ000001","rk":1,"日期":"2026-12-17"}]):
            self.rows.return_value = {"data": sample}
            with self.assertRaises((ValueError, LookupError)):
                self.rank()
        self.api.stock_info_a_code_name.assert_not_called()

    def test_rollover(self):
        self.clock.return_value = "2026-12-19"
        with self.assertRaises(ValueError):
            self.rank()
        self.http.post.assert_not_called()
        self.clock.side_effect = [DAY, "2026-12-19"]
        with self.assertRaises(ValueError):
            self.rank()

    def test_sector(self):
        content = 'var data={"a":"gn_a,甲,3,5,1,-1.1,3,4,sh600001,8,2,1,股甲","b":"gn_b,乙,7,8,1,1.2,3,4,sh600002,9,3,2,股乙"};'
        for encoding in ("utf-8", "gb18030"):
            self.http.get.return_value.content = content.encode(encoding)
            result = f.concept_spot(self.api, DAY)
            self.assertEqual([r["name"] for r in result], ["乙","甲"])
            self.assertEqual(result[0]["pct"], 1.2)
            self.assertIn("新浪",result[0]["hot_tag"])
        self.http.get.return_value.content = b"{}"
        with self.assertRaises(LookupError):
            f.concept_spot(self.api, DAY)


if __name__ == "__main__":
    unittest.main()
