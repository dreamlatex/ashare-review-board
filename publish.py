"""将用于展示的字段发布至独立站点目录，历史分支仅增量保存收盘快照。"""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, time
from http.client import HTTPException
import json
import os
from pathlib import Path
import shutil
import sys
from urllib.request import urlopen

import collect
import trading


def published(dest):
    """定时补跑时核对公开站点，线上结果只用于决定是否跳过部署。"""
    root = "https://dreamlatex.github.io/ashare-review-board/data/"
    expected = dest.read_bytes()
    try:
        for path in ("latest.json", f"history/{dest.name}"):
            with urlopen(root + path, timeout=8) as response:
                if response.read(len(expected) + 1) != expected:
                    return False
        with urlopen(root + "index.json", timeout=8) as response:
            dates = json.loads(response.read(131072))["dates"]
        return isinstance(dates, list) and dates[:1] == [dest.stem]
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return False


def checked(path):
    if path.is_symlink() or not collect._is_date(path.stem):
        raise ValueError("归档路径异常")
    obj = json.loads(path.read_text(encoding="utf-8"))
    collect._validate(obj, path.stem)
    if obj.get("version") != 1 or obj.get("phase") != "close" or obj["hots"].get("date") != path.stem:
        raise ValueError("收盘归档异常")
    return obj


def seed(archive, day, stamp):
    """首次部署仅补之前两个可查交易日的股池，不取历史人气榜。"""
    for _ in range(2):
        try:
            morning = datetime.combine(datetime.fromisoformat(day).date(), time(8), tzinfo=trading.SHANGHAI)
            prior, _, _ = trading.plan(morning, manual=True)
            if prior >= day:
                break
            day = prior
            dest = archive / (day + ".json")
            if dest.exists():
                continue
            obj = collect._download(day, "close", False, stamp)
            collect._write(dest, collect._encode(obj))
        except Exception:
            break


def assemble(archive, site, *, manual=False):
    """主池失败则抛异常，站点发布步骤不会执行。"""
    stamp = collect._clock()
    plan = trading.plan(stamp, manual=manual)
    if plan is None:
        return False
    day, phase, current = plan
    if archive.is_symlink() or site.exists() or site.is_symlink():
        raise ValueError("构建路径异常")
    archive.mkdir(parents=True, exist_ok=True)
    old = sorted(archive.glob("*.json"))
    if old and old[-1].stem > day:
        raise ValueError("拒绝回退最新交易日")
    dest = archive / (day + ".json")
    if dest.exists():
        if phase != "close":
            return False
        snap = checked(dest)
        if not manual and published(dest):
            return False
    else:
        snap = collect._download(day, phase, current, stamp)
        if phase == "close":
            collect._write(dest, collect._encode(snap))
    if not old:
        seed(archive, day, stamp)

    history = site / "data" / "history"
    history.mkdir(parents=True)
    dates = []
    for path in sorted(archive.glob("*.json"), reverse=True):
        checked(path)
        dates.append(path.stem)
        shutil.copyfile(path, history / path.name)
    collect._write(site / "data" / "latest.json", collect._encode(snap))
    collect._write(site / "data" / "index.json", collect._encode({"dates": dates}))
    for name in ("index.html", "style.css", "mode.js", "app.js"):
        shutil.copyfile(collect.PROJECT / "docs" / name, site / name)
    return True


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--site", type=Path, required=True)
    p.add_argument("--now", action="store_true")
    args = p.parse_args()
    try:
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(sink):
            ok = assemble(args.archive, args.site, manual=args.now)
    except Exception as error:
        print(f"Build failed ({type(error).__name__}). Keeping previous deployment.", file=sys.stderr)
        return 1
    if not ok:
        print("No update required.")
        return 0
    data = json.loads((args.site / "data" / "latest.json").read_text(encoding="utf-8"))
    print("Published fields prepared", data["date"], data["phase"], data["capturedAt"])
    print("Pools", len(data["limit"]["items"]), data["limit"]["brokenCount"], data["limit"]["floorCount"])
    print("Rankings", len(data["hots"]["lists"]), "Sectors", len(data["hots"]["plates"]))
    print("Archived days", len(list((args.site / "data" / "history").glob("*.json"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
