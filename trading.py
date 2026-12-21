"""按上海时间确定采集日。对未被交易日历覆盖的工作日拒绝猜测。"""
from datetime import date, datetime, timedelta, timezone

SHANGHAI = timezone(timedelta(hours=8))
# 上交所 2026 年休市安排，已剔除周六、周日
# https://www.sse.com.cn/disclosure/dealinstruc/closed/
_HOLIDAYS_2026 = set("""
01-01 01-02 02-16 02-17 02-18 02-19 02-20 02-23 04-06
05-01 05-04 05-05 06-19 09-25 10-01 10-02 10-05 10-06 10-07
""".split())


def _load_calendar(ak):
    if ak is None:
        import akshare as ak
    load = getattr(ak, "calendar_trade_date_hist_sina", None)
    if load is None:
        load = getattr(ak, "tool_trade_date_hist_sina", None)
    if load is None:
        raise RuntimeError("未找到交易日历接口，请核对 AKShare 版本")
    try:
        records = load()
        if hasattr(records, "to_dict"):
            records = records.to_dict("records")
        days = {date.fromisoformat(str(r["trade_date"])[:10]) for r in records}
        return days, min(days), max(days)
    except Exception as exc:
        raise RuntimeError("交易日历为空、格式错误或下载失败") from exc


def plan(now: datetime, *, manual=False, ak=None) -> tuple[str, str, bool] | None:
    """返回 (交易日, 阶段, 可取附加实时榜单) 或 None。时段按任务实际开始时间计算。"""
    if now.utcoffset() is None:
        raise ValueError("采集时间必须带时区")
    local = now.astimezone(SHANGHAI)
    day = local.date()
    hm = local.hour * 100 + local.minute
    if not manual and not (930 <= hm <= 1140 or 1300 <= hm < 1500 or 1505 <= hm < 1800):
        return None

    # 盘前手动回查从昨天起算，避免使用当天盘前的热度解释上一个收盘日。
    if manual and hm < 930:
        day -= timedelta(days=1)
    calendar = None
    while True:
        if day.weekday() >= 5:
            trading = False
        elif day.year == 2026:
            trading = day.strftime("%m-%d") not in _HOLIDAYS_2026
        elif day == date(2025, 12, 31):
            trading = True  # 2026 元旦假期手动回查
        else:
            if calendar is None:
                calendar = _load_calendar(ak)
            days, first, last = calendar
            if not first <= day <= last:
                raise RuntimeError(f"交易日历仅覆盖 {first} 至 {last}，无法判断 {day}")
            trading = day in days
        if trading:
            current = day == local.date()
            return (day.isoformat(), "close" if not current or hm >= 1505 else "intraday", current)
        if not manual:
            return None
        day -= timedelta(days=1)
