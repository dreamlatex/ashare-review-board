"""在本地私有目录采集快照。仅写 JSON，不启动网络服务。"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from datetime import date, datetime
from pathlib import Path

if __package__:
    from . import market, trading
else:
    import market
    import trading

PROJECT = Path(__file__).resolve().parent
DEFAULT_OUTPUT = PROJECT.parent / "ashare-local-data"


def _clock():
    return datetime.now(trading.SHANGHAI)


def _output(path):
    root = Path(path).expanduser().resolve()
    if root.is_relative_to(PROJECT):
        raise ValueError("请使用项目目录以外的本机私有数据目录")
    for child in ("history", "latest.json", "index.json"):
        if (root / child).is_symlink() or (root / child).resolve().is_relative_to(PROJECT):
            raise ValueError("拒绝通过链接读写数据文件或历史目录")
    return root


def _encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"


def _write(path, text):
    # 同一目录内替换，避免读取到半个 JSON。
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8",
                                     delete=False) as tmp:
        try:
            tmp.write(text)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.replace(tmp.name, path)
        finally:
            tmp.close()
            Path(tmp.name).unlink(missing_ok=True)


def _is_date(stem):
    try:
        return date.fromisoformat(stem).isoformat() == stem
    except ValueError:
        return False


def _validate(s, day):
    if (s.get("date") != day or s.get("limit", {}).get("date") != day
            or s.get("hots", {}).get("date", day) != day or s.get("demo")
            or not isinstance(s["limit"].get("items"), list) or not s["limit"]["items"]
            or not isinstance(s["hots"].get("lists"), list)
            or not isinstance(s["hots"].get("plates"), list)
            or not isinstance(s.get("warnings"), list)):
        raise ValueError("股池为空、跨日或快照字段异常，保留上次采集结果")


def _download(day, phase, current, now):
    started = _clock()
    if started.date() != now.date():
        raise ValueError("日历检查跨越午夜，请重新采集")
    s = market.collect(day, current)
    _validate(s, day)
    if _clock().date() != started.date() or (current and started.date().isoformat() != day):
        raise ValueError("采集跨越交易日，保留上次采集结果")
    if not current and (s["hots"]["lists"] or s["hots"]["plates"]):
        raise ValueError("历史补采不能带入当日榜单")
    extra = any(item.get("key") == "xq_tweet" for item in s["hots"]["lists"])
    s.update(version=1, phase=phase, capturedAt=started.isoformat(timespec="seconds"),
             source="东方财富、雪球 · AKShare" if extra else "东方财富 · AKShare")
    if any("新浪" in str(p.get("hot_tag", "")) for p in s["hots"]["plates"]):
        s["source"] = s["source"].replace("东方财富", "东方财富、新浪")
    if any(i.get("quoteSource") == "腾讯行情" for L in s["hots"]["lists"] for i in L.get("items", [])):
        s["source"] = s["source"].replace("东方财富", "东方财富、腾讯")
    s["hots"]["date"] = day
    return s


def run_once(output=DEFAULT_OUTPUT, *, manual=False):
    """按北京时间执行一次。返回生成或复用的快照，跳过时返回 None。"""
    root = _output(output)
    now = _clock()
    task = trading.plan(now, manual=manual)
    if task is None:
        return None
    day, phase, current = task
    archive = root / "history" / f"{day}.json"
    latest = root / "latest.json"
    if archive.is_symlink():
        raise ValueError("拒绝通过链接读写历史快照")
    if archive.exists():
        if phase != "close":
            return None
        s = json.loads(archive.read_text(encoding="utf-8"))
        _validate(s, day)
        if s.get("phase") != "close" or s.get("version") != 1:
            raise ValueError("该日历史文件格式异常，请先检查，未覆盖")
    else:
        s = _download(day, phase, current, now)
    text = _encode(s)
    # 同一目录使用单个采集进程。盘前补采或系统时钟回拨时避免覆盖更晚数据。
    previous = json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else {}
    if previous.get("date", "") > day or (
        previous.get("date") == day and previous.get("phase") == "close" and phase != "close"
    ):
        return None
    _output(root)
    archive.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if phase == "close" and not archive.exists():
        _write(archive, text)
    dates = sorted((f.stem for f in archive.parent.glob("*.json")
                    if not f.is_symlink() and f.is_file() and _is_date(f.stem)), reverse=True)
    index = root / "index.json"
    index_text = _encode({"dates": dates})
    if not index.exists() or index.read_text(encoding="utf-8") != index_text:
        _write(index, index_text)
    if s != previous:
        _write(latest, text)
    return s


def main(argv=None):
    parser = argparse.ArgumentParser(description="本地采集 A 股复盘快照，默认仅在自动采集时段执行一次")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--now", action="store_true", help="立即采集，盘前或休市时回查上一交易日")
    mode.add_argument("--watch", type=int, nargs="?", const=10, metavar="分钟",
                      help="持续采集，每次间隔至少 5 分钟，默认 10 分钟")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="本机私有数据目录")
    args = parser.parse_args(argv)
    if args.watch is not None and args.watch < 5:
        parser.error("--watch 的间隔必须至少 5 分钟")
    try:
        root = _output(args.output)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    try:
        while True:
            started = time.monotonic()
            try:
                result = run_once(root, manual=args.now)
                if result is None:
                    print("本轮跳过，未更新数据。", flush=True)
                else:
                    print(f"{result['date']} {result['phase']} · 采集于 {result['capturedAt']}"
                          f" · 涨停 {len(result['limit']['items'])} 家 · {root}", flush=True)
                    for warning in result["warnings"]:
                        print("提示 ·", warning)
            except Exception as exc:
                print(f"本轮采集失败（{type(exc).__name__}）· {exc}", file=sys.stderr, flush=True)
                if not args.watch:
                    return 1
            if not args.watch:
                return 0
            time.sleep(max(0, args.watch * 60 - (time.monotonic() - started)))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
