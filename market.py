"""东财涨停复盘采集。由单进程定时任务调用，不负责日历、持久化或发布。

文档 https://akshare.akfamily.xyz/data/stock/stock_quote.html
     https://akshare.akfamily.xyz/data/stock/stock_board.html
"""
from __future__ import annotations

import math
import os
import re
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone

_SHANGHAI = timezone(timedelta(hours=8))


def _today():
    return datetime.now(_SHANGHAI).date().isoformat()


@contextmanager
def _bounded_requests():
    """限制 AKShare 内部 requests 调用，含分页。仅限单任务采集进程。"""
    from requests.adapters import HTTPAdapter

    original = HTTPAdapter.send
    deadline = time.monotonic() + 120
    remaining = 48

    def send(adapter, request, **kwargs):
        nonlocal remaining
        seconds = deadline - time.monotonic()
        if remaining <= 0 or seconds <= 0:
            raise TimeoutError("本轮采集请求预算已用尽")
        remaining -= 1
        kwargs["timeout"] = (min(4.0, seconds), min(10.0, seconds))
        return original(adapter, request, **kwargs)

    HTTPAdapter.send = send
    try:
        yield
    finally:
        HTTPAdapter.send = original


def _records(fn, *, day=None, retry=False, **kwargs):
    # 每个主要接口仅在网络故障时补试一次，禁止循环请求单只股票。
    if day:
        kwargs["date"] = day.replace("-", "")
    try:
        frame = fn(**kwargs)
    except OSError as failure:
        if (not retry or type(failure).__name__ == "Push2RateLimitError" or
                getattr(getattr(failure, "response", None), "status_code", None) == 429):
            raise
        time.sleep(1)
        frame = fn(**kwargs)
    rows = frame.to_dict("records") if hasattr(frame, "to_dict") else frame
    if not rows:
        raise LookupError("无记录，无法确认是否为空池")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("行情结构不符")
    return rows


def _check_date(row, day):
    # 东财股池通常只接受入参日期。若某版本提供交易日期，必须与请求日相同。
    for key in ("交易日期", "交易日", "trade_date", "日期", "date"):
        if key in row and re.sub(r"[-/]", "", str(row[key]))[:8] != day.replace("-", ""):
            raise ValueError("交易日期不符")


def _text(value):
    s = "" if value is None else str(value).strip()
    if s.lower() in {"nan", "none", "nat", "<na>", "-", "--"}:
        return ""
    return re.sub(r"[<>\x00-\x1f\x7f]", "", s)[:100]


def _num(v):
    try:
        x = float(str(v).replace(",", "").removesuffix("%"))
    except (ValueError, TypeError, OverflowError):
        return None
    return x if math.isfinite(x) else None


def _count(v, minimum=0):
    x = _num(v)
    return int(x) if x is not None and x.is_integer() and x >= minimum else None


def _yi(v):
    # 股池原始金额按元入库，接口输出亿元，保留到元。
    n = _num(v)
    return round(n / 100_000_000, 8) if n is not None and n >= 0 else None


def _code(v):
    s = re.sub(r"\.0+$", "", _text(v).upper())
    m = re.fullmatch(r"(?:(SH|SZ|BJ)\.?)?(\d{1,6})(?:\.(SH|SZ|BJ))?", s)
    if not m:
        raise ValueError("股票代码格式不符")
    prefix, digits, suffix = m.groups()
    digits = digits.zfill(6)
    market = {"0": "SZ", "3": "SZ", "6": "SH", "4": "BJ", "8": "BJ", "9": "BJ"}.get(digits[0])
    if (market is None or digits == "000000" or (prefix and market != prefix)
            or (suffix and market != suffix)):
        raise ValueError("股票市场代码不符")
    return market + digits


def _clock(v):
    s = re.sub(r"\.0+$", "", _text(v)).replace(":", "")
    if not re.fullmatch(r"\d{5,6}", s):
        return "—"
    try:
        stamp = datetime.strptime(s.zfill(6), "%H%M%S").strftime("%H:%M:%S")
    except ValueError:
        return "—"
    return stamp if "09:15:00" <= stamp <= "15:00:00" else "—"


def _limit_item(row):
    name = _text(row["名称"])
    if not name:
        raise ValueError("涨停股名称缺失")
    boards = _count(row.get("连板数"), 1)
    board_text = "首板" if boards == 1 else (f"{boards}连板" if boards else "—")
    match = re.fullmatch(r"(\d+)\s*/\s*(\d+)", _text(row.get("涨停统计")))
    return {
        "code": _code(row["代码"]), "name": name,
        "pct": _num(row.get("涨跌幅")), "price": _num(row.get("最新价")),
        "totalCap": _yi(row.get("总市值")), "circCap": _yi(row.get("流通市值")),
        "boards": boards, "boardText": board_text,
        "stat": f"{match[1]}天{match[2]}板" if match else "",
        "firstTime": _clock(row.get("首次封板时间")),
        "lastTime": _clock(row.get("最后封板时间")),
        "sealAmt": _yi(row.get("封板资金")), "openCount": _count(row.get("炸板次数")),
        "industry": _text(row.get("所属行业")), "concepts": [],
    }


def _pool_codes(ak, method, day, locked):
    rows = _records(getattr(ak, method), day=day, retry=True)
    for r in rows:
        _check_date(r, day)
    codes = {_code(r["代码"]) for r in rows}
    if codes & locked:
        raise ValueError("同一股票同时出现在不相容的股池")
    return sorted(codes)


def _em(ak, day):
    rows = _records(ak.stock_hot_rank_em, retry=True)
    items = []
    for r in rows:
        _check_date(r, day)
        item = {"rank": _count(r["当前排名"], 1), "code": _code(r["代码"]),
                "name": _text(r["股票名称"]), "pct": _num(r.get("涨跌幅"))}
        if not item["rank"] or not item["name"]:
            raise ValueError("东财人气排名或名称缺失")
        items.append(item)
    items.sort(key=lambda x: x["rank"])
    if ([r["rank"] for r in items] != list(range(1, len(items) + 1))
            or len({r["code"] for r in items}) != len(items)):
        raise ValueError("东财人气排名断档、重复或代码重复")
    return {"key": "em", "name": "东方财富人气榜", "src": "东方财富",
            "weight": 1.0, "items": items}


def _xq(ak, day):
    # 讨论榜只使用来源行序，不把「关注」当作涨跌幅，也不将其冒充实时热股榜。
    rows = _records(ak.stock_hot_tweet_xq, symbol="最热门")
    items = []
    for i, r in enumerate(rows[:100], 1):
        _check_date(r, day)
        items.append({"rank": i, "code": _code(r["股票代码"]),
                      "name": _text(r["股票简称"]), "pct": None})
    if not all(x["name"] for x in items) or len({x["code"] for x in items}) != len(items):
        raise ValueError("雪球讨论榜标的异常")
    return {"key": "xq_tweet", "name": "雪球讨论榜·最热门", "src": "雪球",
            "weight": 1.0, "items": items}


def _boards(ak, day):
    rows = _records(ak.stock_board_concept_name_em)
    groups = {}
    for r in rows:
        _check_date(r, day)
        code = _text(r["板块代码"]).upper()
        name, pct = _text(r["板块名称"]), _num(r["涨跌幅"])
        if name and re.fullmatch(r"BK\d+", code) and pct is not None:
            groups[code] = {"code": code, "name": name, "pct": pct}
    if not groups:
        raise LookupError("无有效板块行情")
    ordered = sorted(groups.values(), key=lambda x: (-x["pct"], x["code"]))[:12]
    return [{**p, "rank": i} for i, p in enumerate(ordered, 1)]


def _memberships(ak, day, plates, by_code, warnings):
    done = 0
    for plate in plates[:5]:
        try:
            rows = _records(ak.stock_board_concept_cons_em, symbol=plate["code"])
            for row in rows:
                _check_date(row, day)
            matches = {_code(row["代码"]) for row in rows} & by_code.keys()
        except Exception:
            continue
        done += 1
        for code in matches:
            by_code[code]["concepts"].append({"name": plate["name"], "pct": plate["pct"]})
        plate["tag"] = f"{len(matches)}家涨停"
    if plates:
        warnings.append(f"概念关联仅抽取东财涨幅前 {min(5, len(plates))} 个板块，"
                        f"成功 {done} 个。未匹配不代表无其他概念。")


def _collect(day, current, ak):
    warnings = []

    def optional(label, func):
        try:
            return func()
        except Exception as e:
            # 网络异常文本可能含第三方 URL 或令牌，不写入对外快照。
            warnings.append(f"{label}未取得或无法确认（{type(e).__name__}）")
            return None

    rows = _records(ak.stock_zt_pool_em, day=day, retry=True)
    for row in rows:
        _check_date(row, day)
    items = [_limit_item(r) for r in rows]
    by_code = {r["code"]: r for r in items}
    if len(items) != len(by_code):
        raise ValueError("涨停池含重复股票")
    if any(None in (r["boards"], r["sealAmt"], r["openCount"]) or
           "—" in (r["firstTime"], r["lastTime"]) for r in items):
        warnings.append("部分涨停字段缺失，相关指标可能不完整。")
    broken = optional("炸板池", lambda: _pool_codes(ak, "stock_zt_pool_zbgc_em", day, by_code.keys()))
    floors = optional("跌停池", lambda: _pool_codes(ak, "stock_zt_pool_dtgc_em", day, by_code.keys()))
    limit = {"date": day, "items": items, "floorCodes": floors,
             "brokenCount": len(broken) if broken is not None else None,
             "floorCount": len(floors) if floors is not None else None}

    lists, plates = [], []
    if current and day == _today():
        lite = os.environ.get("MARKET_LIGHT") == "1"
        if lite:
            from fallback import rank_only, concept_spot
            em = optional("东财人气榜", lambda: rank_only(ak, day, by_code))
            if em:
                from quote_fill import fill
                fill(em["items"], day)
        else:
            em = optional("东财人气榜", lambda: _em(ak, day))
        if em:
            lists.append(em)
            if len(em["items"]) < 100:
                warnings.append(f"东财人气榜仅返回 {len(em['items'])} 只，覆盖不足 100 只。")
        if os.environ.get("MARKET_XQ") == "1":
            xq = optional("雪球讨论榜", lambda: _xq(ak, day))
            if xq:
                if em:
                    em["weight"], xq["weight"] = 0.8, 0.2
                lists.append(xq)
        if lite:
            plates = optional("新浪概念涨幅榜", lambda: concept_spot(ak, day)) or []
            if em and any(i.get("pct") is None for i in em["items"]):
                warnings.append("部分人气股缺少可核对的同日涨幅，已排除在涨幅统计之外。")
        else:
            plates = optional("东财概念涨幅榜", lambda: _boards(ak, day)) or []
            _memberships(ak, day, plates, by_code, warnings)
        if day != _today():
            warnings.append("采集跨越午夜，已移除无法按日期查询的榜单和板块。")
            lists, plates = [], []
            for item in items:
                item["concepts"] = []
    else:
        warnings.append("仅有按日期查询的股池，未混入当前人气榜或板块。")
    return {"date": day, "limit": limit, "hots": {"lists": lists, "plates": plates},
            "warnings": warnings}


def collect(day: str, current: bool, ak=None) -> dict:
    """day 为 YYYY-MM-DD。无主池抛 LookupError，异常主池禁止发布。

    current 仅允许采集上海本日无日期参数的附加接口。ak 可注入离线替身。
    """
    if date.fromisoformat(day).isoformat() != day or day > _today():
        raise ValueError("日期应为 YYYY-MM-DD 且不能晚于上海当日")
    if ak is not None:
        return _collect(day, current, ak)
    import akshare

    with _bounded_requests():
        return _collect(day, current, akshare)
