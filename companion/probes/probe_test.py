#!/usr/bin/env python
"""逐项实测桥接探针接口(component v12):probe_units/probe_bag/add_money/probe_builds/path_check/chat/dialogue_*/use_item。
前提:游戏已在地图内(用 debug_game.py flow 进档)。结果同时打印并存 debug_shots/probe_latest.json。
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import httpx
import pyautogui

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BRIDGE = "http://127.0.0.1:18765"
OUT_DIR = Path(__file__).resolve().parent.parent / "debug_shots"
results: dict = {}


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def cmd(ctype: str, args: dict | None = None) -> dict:
    body = {"id": f"probe-{int(time.time()*1000)}", "type": ctype, "args": args or {}}
    r = httpx.post(f"{BRIDGE}/command", json=body, timeout=10)
    out = r.json()
    log(f"{ctype} {args or {}} -> ok={out.get('ok')} status={out.get('status')} err={out.get('error')}")
    return out


def state() -> dict:
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json()


def shot(name: str):
    OUT_DIR.mkdir(exist_ok=True)
    p = OUT_DIR / f"probe_{name}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagdiff(a: list, b: list) -> list:
    ma = {x["propsID"]: x["count"] for x in a}
    mb = {x["propsID"]: x["count"] for x in b}
    diffs = []
    for k in sorted(set(ma) | set(mb)):
        if ma.get(k, 0) != mb.get(k, 0):
            diffs.append({"propsID": k, "before": ma.get(k, 0), "after": mb.get(k, 0)})
    return diffs


def main() -> int:
    st = state().get("state") or {}
    log(f"初始 state player={st.get('player')} map={st.get('map')} blocking={st.get('uiBlocking')} dialogue={st.get('dialogueActive')}")
    results["initial_state"] = st

    # 1) 附近 NPC 枚举
    for rng in (2, 6):
        r = cmd("probe_units", {"range": rng})
        units = (r.get("data") or {}).get("units") or []
        results[f"probe_units_{rng}"] = units
        log(f"  range={rng} units={json.dumps(units, ensure_ascii=False)[:600]}")

    # 2) 背包读取
    r = cmd("probe_bag")
    bag = (r.get("data") or {})
    results["bag_before"] = bag
    log(f"  allProps={len(bag.get('allProps') or [])} showProps={len(bag.get('showProps') or [])}")
    for it in bag.get("allProps") or []:
        log(f"    bag {it}")

    # 3) 灵石差分: +100 灵石前后对比
    cmd("add_money", {"amount": 100})
    time.sleep(0.5)
    r = cmd("probe_bag")
    bag2 = (r.get("data") or {})
    results["bag_after_money"] = bag2
    alld = bagdiff(bag.get("allProps") or [], bag2.get("allProps") or [])
    showd = bagdiff(bag.get("showProps") or [], bag2.get("showProps") or [])
    results["money_diff_all"] = alld
    results["money_diff_show"] = showd
    log(f"  灵石差分 allProps={alld} showProps={showd}")

    # 4) 建筑列表(取离玩家最近的 8 个)
    r = cmd("probe_builds")
    builds = (r.get("data") or {}).get("builds") or []
    pl = st.get("player") or {}
    def dist(b):
        return abs(b.get("x", 0) - pl.get("x", 0)) + abs(b.get("y", 0) - pl.get("y", 0))
    builds_sorted = sorted(builds, key=dist)[:8]
    results["builds_nearest"] = builds_sorted
    log(f"  builds total={len(builds)} nearest={json.dumps(builds_sorted, ensure_ascii=False)[:800]}")

    # 5) 寻路预检:近点(+2,0)与远点(+50,+50)
    for label, (tx, ty) in {"near": (pl.get("x", 0) + 2, pl.get("y", 0)), "far": (pl.get("x", 0) + 50, pl.get("y", 0) + 50)}.items():
        cmd("path_check", {"x": tx, "y": ty})
        for _ in range(10):
            time.sleep(0.7)
            pc = (state().get("state") or {}).get("pathCheck")
            if pc and pc.get("ok") is not None:
                break
        results[f"path_{label}_{tx}_{ty}"] = pc
        log(f"  path_check ({tx},{ty}) -> {pc}")

    # 6) use_item 负向测试(不存在的 propsID)
    r = cmd("use_item", {"propsID": 999999})
    results["use_item_missing"] = r
    log(f"  use_item missing -> {r}")

    # 7) 对话:找最近的非玩家单位聊天
    units = results.get("probe_units_6") or results.get("probe_units_2") or []
    npc = next((u for u in units if not u.get("isPlayer") and not u.get("isDie")), None)
    if npc:
        log(f"  尝试与 NPC 对话 unitID={npc.get('unitID')} at ({npc.get('x')},{npc.get('y')})")
        r = cmd("chat", {"unitID": npc["unitID"]})
        results["chat"] = r
        time.sleep(1.5)
        shot("after_chat")
        ds = cmd("dialogue_state")
        results["dialogue_state_1"] = ds
        log(f"  dialogue_state -> {json.dumps(ds.get('data'), ensure_ascii=False)[:800]}")
        time.sleep(1)
        rn = cmd("dialogue_next")
        results["dialogue_next"] = rn
        time.sleep(1.5)
        ds2 = cmd("dialogue_state")
        results["dialogue_state_2"] = ds2
        log(f"  next后 dialogue_state -> {json.dumps(ds2.get('data'), ensure_ascii=False)[:800]}")
        opts = ((ds2.get("data") or {}).get("options") or [])
        if opts:
            ro = cmd("dialogue_option", {"index": 0})
            results["dialogue_option0"] = ro
            time.sleep(1.5)
            shot("after_option")
        rc = cmd("dialogue_close")
        results["dialogue_close"] = rc
        time.sleep(1)
        ds3 = cmd("dialogue_state")
        results["dialogue_state_after_close"] = ds3
        shot("after_close")
    else:
        log("  附近无 NPC,跳过对话测试(需要先走到 NPC 身边)")
        results["chat"] = "skipped_no_npc"

    # 8) 吃药正向测试:背包里找名字带 丹/药/回/食 的第一件,hp 前后对比
    st_now = state().get("state") or {}
    hp0 = (st_now.get("player") or {}).get("hp")
    cand = next((it for it in (bag2.get("allProps") or [])
                 if any(k in (it.get("name") or "") for k in ("丹", "药", "回血", "灵草", "果", "酒"))), None)
    if cand:
        log(f"  尝试使用物品 {cand}")
        r = cmd("use_item", {"propsID": cand["propsID"]})
        results["use_item_positive"] = r
        time.sleep(1.5)
        st2 = state().get("state") or {}
        hp1 = (st2.get("player") or {}).get("hp")
        results["use_item_hp"] = {"before": hp0, "after": hp1}
        log(f"  hp {hp0} -> {hp1}")
        shot("after_use_item")
    else:
        log("  背包无可用丹药类物品,跳过吃药正向测试")
        results["use_item_positive"] = "skipped_no_candidate"

    out = OUT_DIR / "probe_latest.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"结果已存 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
