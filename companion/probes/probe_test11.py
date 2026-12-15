#!/usr/bin/env python
"""第十一轮:验证通用 invoke/get/scene_snapshot(一次性接口,后续不再改 mod)。
对照 probe_quests 专用探针;然后读当前主线任务与附近场景可交互物(建筑/子建筑/单位)。
纯读屏,不做动作(动作验证在后续游玩脚本)。
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BRIDGE = "http://127.0.0.1:18765"
OUT = Path(__file__).resolve().parent.parent / "debug_shots"
R: dict = {}


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def cmd(t, a=None, timeout=30):
    try:
        r = httpx.post(f"{BRIDGE}/command", json={"id": f"p11-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=timeout).json()
        log(f"{t} {a or {}} -> ok={r.get('ok')} err={r.get('error')}")
        return r
    except Exception as ex:
        log(f"{t} {a or {}} -> EXCEPTION {ex}")
        return {"ok": False, "error": f"exception:{ex}"}


def brief(obj, n=1500):
    s = json.dumps(obj, ensure_ascii=False)
    return s[:n]


def main():
    time.sleep(2)
    # 1) 专用探针基线
    r = cmd("probe_quests")
    R["probe_quests"] = r.get("data")
    log(f"probe_quests: {brief(r.get('data'))}")

    # 2) 通用 invoke:player.GetTask(Main=1)
    r = cmd("invoke", {"targetKind": "player", "method": "GetTask", "args": [1]})
    R["invoke_gettask_main"] = r.get("data")
    log(f"invoke GetTask(1): {brief(r.get('data'))}")

    # 3) 通用 get:player.allTask(全量)
    r = cmd("get", {"targetKind": "player", "path": "allTask"})
    R["get_allTask"] = r.get("data")
    log(f"get allTask: {brief(r.get('data'))}")

    # 4) 通用 invoke 静态方法:GameTool.LS 验证类型解析与字符串参数
    r = cmd("invoke", {"targetKind": "static", "typeName": "GameTool", "method": "LS", "args": ["前往太行山"]})
    R["invoke_ls"] = r.get("data")
    log(f"invoke GameTool.LS: {brief(r.get('data'))}")

    # 5) 通用 get:gprop world.safe? 取 g.world 后读 playerUnit 的 unitID 链
    r = cmd("get", {"targetKind": "gprop", "prop": "world", "path": "playerUnit.data.unitData.unitID"})
    R["get_gworld_chain"] = r.get("data")
    log(f"get g.world.playerUnit...unitID: {brief(r.get('data'))}")

    # 6) 场景结构化快照:附近建筑(修炼地/客栈等子建筑)+单位+追踪任务
    r = cmd("scene_snapshot", {"radius": 15})
    R["scene_snapshot"] = r.get("data")
    log(f"scene_snapshot: {brief(r.get('data'), 3000)}")

    (OUT / "probe11_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    log("done -> probe11_latest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
