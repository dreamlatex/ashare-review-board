"""可选批量补全。腾讯行情仅用作同日名称和涨跌幅的补充，不更改股池或排名。

字段参考 https://github.com/mumuy/api/blob/master/docs/stock.md
与 https://github.com/wsyqn6/a-stock-watch/blob/master/src/dataSource.ts
属公开数据格式观察，无稳定性承诺。字段变化时将无法校验的记录留空。
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone

_CN = timezone(timedelta(hours=8))
_TICKER = re.compile(r"(?:SH6|SZ[03]|BJ[489])[0-9]{5}")
_ROW = re.compile(r'v_([a-zA-Z]{2}[0-9]{6})\s*=\s*"([^"\r\n]*)"\s*;?')


def _now():
    return datetime.now(_CN)


def _query(codes):
    import requests
    url = "https://qt.gtimg.cn/q=" + ",".join(code.lower() for code in codes)
    response = requests.get(url, timeout=(4, 10), allow_redirects=False)
    if response.status_code != 200 or len(response.content) > 1_000_000:
        return ""
    return response.content.decode("gb18030")


def _parse(code, raw, now):
    parts = raw.split("~")
    # 字段 40 正常为空。保守跳过停牌、退市和未知标识。
    if len(parts) < 41 or parts[2] != code[2:] or parts[40].strip():
        return None
    name = parts[1].strip()
    if not name or len(name) > 40 or re.search(r'[<>\x00-\x1f\x7f]', name):
        return None
    if not re.fullmatch(r"\d{14}", parts[30]):
        return None
    try:
        stamp = datetime.strptime(parts[30], "%Y%m%d%H%M%S").replace(tzinfo=_CN)
        last, prev, opened, volume, delta, pct, high, low = (
            float(parts[i]) for i in (3, 4, 5, 6, 31, 32, 33, 34)
        )
    except (ValueError, OverflowError):
        return None
    if stamp.date() != now.date() or stamp > now + timedelta(seconds=60):
        return None
    if stamp.strftime("%H%M") < "0925":
        return None
    # 午休允许保留午盘；收盘后只认 15:00 起的有效同日记录。
    if now.strftime("%H%M") >= "1505":
        if stamp.hour < 15:
            return None
    else:
        reference = now
        if "1130" <= now.strftime("%H%M") < "1300":
            reference = now.replace(hour=11, minute=30, second=0, microsecond=0)
        if reference - stamp > timedelta(minutes=20):
            return None
    if not all(math.isfinite(v) for v in (last, prev, opened, volume, delta, pct, high, low)):
        return None
    if (prev <= 0 or volume <= 0 or low <= 0 or not low <= last <= high
            or not low <= opened <= high):
        return None
    if abs(last - prev - delta) > 0.011 or abs((last - prev) / prev * 100 - pct) > 0.02:
        return None
    return name, pct, stamp.isoformat(timespec="seconds")


def _missing_name(row):
    return row.get("name") in (None, "", row["code"], row["code"][2:])


def fill(items, day):
    """每轮最多发出一次请求，按交易所和证券代码关联，返回补到字段的股票数。"""
    if day != _now().date().isoformat():
        return 0
    targets = {x["code"]: x for x in items if isinstance(x, dict)
               and isinstance(x.get("code"), str) and _TICKER.fullmatch(x["code"])
               and (x.get("pct") is None or _missing_name(x))}
    if not 1 <= len(targets) <= 100:
        return 0
    try:
        response = _query(targets)
    except Exception:
        return 0
    now = _now()
    if not response or day != now.date().isoformat():
        return 0
    found = {}
    for code, raw in _ROW.findall(response):
        key = code.upper()
        if key in targets:
            found[key] = None if key in found else _parse(key, raw, now)
    changed = 0
    for code, record in found.items():
        if record is None:
            continue
        name, pct, stamp = record
        row = targets[code]
        if _missing_name(row):
            row["name"] = name
        if row.get("pct") is None:
            row["pct"] = pct
        row.update(quoteSource="腾讯行情", quoteAt=stamp)
        changed += 1
    return changed
