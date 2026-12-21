"""腾讯批量行情补全的纯离线测试。"""
from datetime import datetime
from unittest import TestCase
from unittest.mock import Mock, patch

if __package__:
    from . import quote_fill as q
else:
    import quote_fill as q

DAY = "2026-12-18"


def quote(code="SZ000001", **updates):
    fields = [""] * 50
    fields[1:7] = ["样例甲", code[2:], "10.5", "10", "10.2", "30"]
    fields[30:35] = ["20261218150103", "0.5", "5.00", "10.8", "10.0"]
    for k, value in updates.items():
        fields[int(k)] = value
    return f'v_{code.lower()}="{"~".join(fields)}";'


class QuoteTests(TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat(DAY + "T17:10:00+08:00")
        self.clock = self.enterContext(patch.object(q, "_now", return_value=self.now))
        self.http = Mock()
        self.enterContext(patch.dict("sys.modules", {"requests": self.http}))
        self.reply = self.http.get.return_value
        self.reply.status_code = 200
        self.orig = {"code": "SZ000001", "name": "SZ000001", "rank": 1, "pct": None}

    def test_batch(self):
        rows = [self.orig.copy(), {"code":"SH600001","name":"原名称","pct":None},
                {"code":"SH600002","name":"SH600002","pct":2.0},
                {"code":"SH600003","name":"原名称","pct":0.0}]
        self.reply.content = (quote("SH600002")+quote("SH600001")+quote()).encode("gb18030")
        self.assertEqual(q.fill(rows, DAY), 3)
        self.assertEqual(rows[0]["name"],"样例甲")
        self.assertEqual(rows[0]["pct"],5.0)
        self.assertEqual(rows[0]["quoteAt"],DAY+"T15:01:03+08:00")
        self.assertEqual(rows[1]["name"],"原名称")
        self.assertEqual(rows[2]["pct"],2.0)
        self.assertNotIn("quoteAt",rows[3])
        self.http.get.assert_called_once_with("https://qt.gtimg.cn/q=sz000001,sh600001,sh600002",
                                             timeout=(4,10),allow_redirects=False)

    def test_unusable(self):
        for k, bad in ((2,"000002"), (3,"0"), (4,"0"), (5,"0"), (6,"0"), (40,"S"),
                       (40,"D"), (30,"20261217150100"), (30,"20261218145859"),
                       (30,"20261218175959"), (30,"20261218156112"), (30,""),
                       (32,"NaN"), (32,"1.0"), (31,"1.0"), (33,"10.0"), (34,"11.0")):
            self.reply.content = quote(**{str(k):bad}).encode("gb18030")
            x = self.orig.copy()
            self.assertEqual(q.fill([x], DAY), 0, (k,bad))
            self.assertEqual(x, self.orig)

    def test_malformed(self):
        for data in ("", quote("SH000001"), quote()+quote(), "v_sz000001=bad;", "not a quote"):
            self.reply.content = data.encode("gb18030")
            self.assertEqual(q.fill([self.orig.copy()], DAY),0)

    def test_intraday(self):
        self.clock.return_value = self.now.replace(hour=10)
        self.reply.content = quote(**{"30":"20261218100503"}).encode("gb18030")
        self.assertEqual(q.fill([self.orig.copy()], DAY), 1)
        self.reply.content = quote(**{"30":"20261218093000"}).encode("gb18030")
        self.assertEqual(q.fill([self.orig.copy()], DAY), 0)
        self.clock.return_value = self.now.replace(hour=12)
        self.reply.content = quote(**{"30":"20261218113001"}).encode("gb18030")
        self.assertEqual(q.fill([self.orig.copy()], DAY), 1)

    def test_offline(self):
        self.assertEqual(q.fill([self.orig.copy()], "2026-12-17"),0)
        self.assertEqual(q.fill([], DAY), 0)
        self.http.get.assert_not_called()
        self.reply.status_code=429
        self.assertEqual(q.fill([self.orig.copy()], DAY), 0)
        self.http.get.assert_called_once()
        self.http.get.side_effect=TimeoutError()
        self.assertEqual(q.fill([self.orig.copy()], DAY), 0)
