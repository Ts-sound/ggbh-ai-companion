#!/usr/bin/env python
"""GGBH 桥接统一 CLI：所有读屏与动作走这一个入口，不再为每步新建脚本。

在 companion 目录下运行：
  uv run python tools/ctl.py obs                     # 结构化读屏
  uv run python tools/ctl.py hud                     # 全部 UI 文本（格子属性读数）
  uv run python tools/ctl.py click <文字> [path片段]  # 按文字/路径点活跃按钮
  uv run python tools/ctl.py go <x> <y>              # path_check + move_to + 等到站立
  uv run python tools/ctl.py adv [n]                 # 推进类按钮(确定/开始战斗/进入/继续/投宿)
  uv run python tools/ctl.py talk [n]                # 对话推进(选项按偏好/btnNext)
  uv run python tools/ctl.py fight [n]               # 战斗技能轮换直到结束
  uv run python tools/ctl.py scan <cx> <cy> [--radius R] [--threshold T] [--max N]
  uv run python tools/ctl.py watch [间隔秒] [次数]
  uv run python tools/ctl.py shot [名字]              # 置顶后截图到 debug_shots/
  uv run python tools/ctl.py cmd <命令> [key=value ... | '{json}']
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from ggbh import actions, screen
from ggbh.bridge import cmd as bridge_cmd


def parse_args(kv: list[str] | None) -> dict | None:
    if not kv:
        return None
    raw = " ".join(kv)
    if raw.strip().startswith("{"):
        return json.loads(raw)
    d = {}
    for tok in raw.split():
        if "=" not in tok:
            continue
        k, v = tok.split("=", 1)
        if v == "true":
            v = True
        elif v == "false":
            v = False
        elif v.lstrip("-").isdigit():
            v = int(v)
        d[k] = v
    return d


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="GGBH 桥接统一 CLI")
    sub = ap.add_subparsers(dest="mode", required=True)

    p = sub.add_parser("cmd", help="发原始桥接命令")
    p.add_argument("type")
    p.add_argument("params", nargs=argparse.REMAINDER)

    sub.add_parser("obs", help="结构化读屏")
    sub.add_parser("hud", help="打印全部 UI 文本")

    p = sub.add_parser("watch", help="定时重复读屏")
    p.add_argument("every", nargs="?", type=float, default=2.0)
    p.add_argument("times", nargs="?", type=int, default=5)

    p = sub.add_parser("click", help="按文字/路径点活跃按钮")
    p.add_argument("text", nargs="?", default="")
    p.add_argument("path", nargs="?", default=None)

    p = sub.add_parser("go", help="移动并等待")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)

    p = sub.add_parser("adv", help="推进类按钮")
    p.add_argument("n", nargs="?", type=int, default=8)

    p = sub.add_parser("talk", help="推进剧情对话")
    p.add_argument("n", nargs="?", type=int, default=20)

    p = sub.add_parser("fight", help="战斗技能轮换")
    p.add_argument("n", nargs="?", type=int, default=40)

    p = sub.add_parser("scan", help="按环扫描灵气值")
    p.add_argument("cx", type=int)
    p.add_argument("cy", type=int)
    p.add_argument("--radius", type=int, default=6)
    p.add_argument("--threshold", type=int, default=20)
    p.add_argument("--max", type=int, default=0)

    p = sub.add_parser("shot", help="临时切前台截图（整屏）")
    p.add_argument("name", nargs="?", default="ctl_shot")

    p = sub.add_parser("wgc", help="WGC 按窗口截图（不受遮挡，无需切前台）")
    p.add_argument("name", nargs="?", default="wgc_shot")

    p = sub.add_parser("wgcclick", help="按 WGC 帧坐标真实点击游戏窗口（先 WGC 抓帧换算屏幕坐标）")
    p.add_argument("fx", type=int)
    p.add_argument("fy", type=int)
    p.add_argument("fw", nargs="?", type=int, default=0)
    p.add_argument("fh", nargs="?", type=int, default=0)

    a = ap.parse_args(argv)
    if a.mode == "cmd":
        print(json.dumps(bridge_cmd(a.type, parse_args(a.params)), ensure_ascii=False, indent=1, default=str))
    elif a.mode == "obs":
        screen.dump("obs")
    elif a.mode == "hud":
        screen.print_hud()
    elif a.mode == "watch":
        actions.watch(a.every, a.times)
    elif a.mode == "click":
        return actions.click_text(a.text, a.path)
    elif a.mode == "go":
        actions.go(a.x, a.y)
    elif a.mode == "adv":
        actions.adv(a.n)
    elif a.mode == "talk":
        actions.talk(a.n)
    elif a.mode == "fight":
        actions.fight(a.n)
    elif a.mode == "scan":
        actions.scan(a.cx, a.cy, a.radius, a.threshold, a.max)
    elif a.mode == "shot":
        actions.shot(a.name)
    elif a.mode == "wgc":
        from ggbh.capture import wgc_shot
        wgc_shot(a.name)
    elif a.mode == "wgcclick":
        from ggbh.capture import wgc_click
        wgc_click(a.fx, a.fy, a.fw, a.fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
