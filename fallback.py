"""仅供当日采集的轻量榜单。无逐股行情请求，不记录 HTTP 响应。

接口与 AKShare 1.20.82 的 stock_hot_rank_em 第一阶段及
stock_sector_spot(indicator="概念") 对照，新浪仅接受 HTTPS。
"""
from __future__ import annotations

import json
import re

if __package__:
    from . import market
else:
    import market


def _current(day):
    if day != market._today():
        raise ValueError("即时榜单不能用于其他交易日")


def _ranking():
    import requests

    response = requests.post(
        "https://emappdata.eastmoney.com/stockrank/getAllCurrentList",
        json={"appId": "appId01", "globalId": "786e4c21-70dc-435a-93bb-38",
              "marketType": "", "pageNo": 1, "pageSize": 100},
        timeout=(4, 10), allow_redirects=False,
    )
    response.raise_for_status()
    if response.status_code != 200:
        raise ValueError("排名请求未返回正常响应")
    return response.json()["data"]


def _lookup(ak, needed):
    """名称表仅用于补名称。任何失败都不影响已取到的名次和代码。"""
    result = {}
    if needed:
        try:
            records = market._records(ak.stock_info_a_code_name)
            for row in records:
                try:
                    code = market._code(row.get("code"))
                except ValueError:
                    continue
                if code in needed:
                    name = market._text(row.get("name"))
                    if name:
                        result[code] = name
        except Exception:
            pass
    return result


def rank_only(ak, day, by_code):
    """使用东财当前名次；仅对同日涨停池成员提供涨跌幅。"""
    _current(day)
    rows = _ranking()
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise LookupError("东财人气榜为空或长度异常")
    items, seen = [], set()
    for row in rows:
        market._check_date(row, day)
        code = market._code(row["sc"])
        rank = market._count(row["rk"], 1)
        if rank is None or code in seen:
            raise ValueError("人气排名异常或股票重复")
        seen.add(code)
        pool = by_code.get(code, {})
        name = market._text(pool.get("name")) or market._text(
            row.get("stockName") or row.get("securityName") or row.get("name")
        )
        items.append({"rank": rank, "code": code, "name": name, "pct": market._num(pool.get("pct"))})
    items.sort(key=lambda x: x["rank"])
    if [r["rank"] for r in items] != list(range(1, len(items) + 1)):
        raise ValueError("人气榜名次断档或重复")
    names = _lookup(ak, {x["code"] for x in items if not x["name"]})
    for item in items:
        if not item["name"]:
            item["name"] = names.get(item["code"], item["code"])
    _current(day)
    return {"key": "em", "name": "东方财富人气榜 · 名次版",
            "src": "东方财富", "weight": 1.0, "items": items}


def _sina_data():
    import requests

    response = requests.get(
        "https://money.finance.sina.com.cn/q/view/newFLJK.php",
        params={"param": "class"}, timeout=(4, 10), allow_redirects=False,
    )
    response.raise_for_status()
    if response.status_code != 200:
        raise ValueError("概念请求未返回正常响应")
    try:
        text = response.content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = response.content.decode("gb18030")
    # 新浪返回 JSON 或前置变量赋值，禁止执行远程脚本。
    data = json.loads(text[text.index("{"):].strip().removesuffix(";"))
    if not isinstance(data, dict):
        raise ValueError("新浪板块结构异常")
    return data.values()


def concept_spot(ak, day):
    """按新浪概念板块自身涨跌幅排序，不与东财板块代码混用。"""
    _current(day)
    groups = {}
    for value in _sina_data():
        fields = value.split(",") if isinstance(value, str) else []
        if len(fields) != 13:
            continue
        code, name = map(market._text, fields[:2])
        pct = market._num(fields[5])
        if name and re.fullmatch(r"[A-Za-z0-9_-]{1,50}", code) and pct is not None:
            groups[code] = {"code": code, "name": name, "pct": pct, "hot_tag": "新浪概念 · 涨幅榜"}
    _current(day)
    if not groups:
        raise LookupError("新浪概念板块无有效记录")
    ordered = sorted(groups.values(), key=lambda p: (-p["pct"], p["code"]))[:12]
    return [dict(p, rank=i) for i, p in enumerate(ordered, 1)]
