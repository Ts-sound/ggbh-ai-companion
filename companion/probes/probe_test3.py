#!/usr/bin/env python
"""第三轮实测(v14):对话深读(画面文本/选项按钮文字)、选项映射、give 确认、战斗技能轮询+退出。前提:已进地图。"""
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


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def cmd(ctype, args=None):
    body = {"id": f"probe3-{int(time.time()*1000)}", "type": ctype, "args": args or {}}
    r = httpx.post(f"{BRIDGE}/command", json=body, timeout=10)
    out = r.json()
    log(f"{ctype} {args or {}} -> ok={out.get('ok')} status={out.get('status')} err={out.get('error')} data={json.dumps(out.get('data'), ensure_ascii=False)[:500]}")
    return out


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def bag():
    return (cmd("probe_bag").get("data") or {}).get("allProps") or []


def count_of(items, pid):
    return sum(i["count"] for i in items if i["propsID"] == pid)


def shot(name):
    p = OUT_DIR / f"probe3_{name}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def dlg_state(tag):
    r = cmd("dialogue_state")
    d = r.get("data") or {}
    results[tag] = d
    log(f"  [{tag}] uiText={d.get('uiText')!r} left={d.get('uiLeftName impression') or d.get('uiLeftName')} right={d.get('uiRightName')} visible={d.get('visibleTexts')} nodeText={d.get('nodeText')!r} optionsRaw={d.get('nodeOptionsRaw')!r}")
    return d


def main():
    units = (cmd("probe_units", {"range": 6}).get("data") or {}).get("units") or []
    npc = next((u for u in units if u.get("unitID") == "WIasf7"), None) or next((u for u in units if not u.get("isPlayer") and not u.get("isDie")), None)
    log(f"对话目标: {npc}")
    if not npc:
        results["no_npc"] = True
        return 1
    uid = npc["unitID"]

    # 1) 聊天深读
    cmd("chat", {"unitID": uid})
    time.sleep(2.5)
    shot("chat_open")
    d1 = dlg_state("chat_state_1")
    time.sleep(1)
    cmd("dialogue_next")
    time.sleep(2)
    d2 = dlg_state("chat_state_2_after_next")
    shot("chat_after_next")

    # 2) 按画面文字找选项:visibleTexts 里含 谈论/闲聊 的位置 -> 试 activeOptions 同序号
    vis = d2.get("visibleTexts") or []
    opts = d2.get("options") or []
    log(f"  visibleTexts={vis} activeOptions={opts}")
    # 试点击 activeOptions 序号 0(上一轮手动验证过不崩),看画面变化
    cmd("dialogue_option", {"index": 0})
    time.sleep(2)
    shot("chat_option0")
    d3 = dlg_state("chat_state_3_after_option0")
    cmd("dialogue_close")
    time.sleep(1)
    dlg_state("chat_state_after_close")

    # 3) give 确认流
    n0 = count_of(bag(), 6071014)
    cmd("give_item", {"unitID": uid, "propsID": 6071014, "count": 1})
    time.sleep(2.5)
    shot("give_prompt")
    dg = dlg_state("give_state_1")
    # 在 visibleTexts/activeOptions 里找确认类文字
    cand_idx = None
    for o in opts_give(o_dg) if False else (dg.get("options") or []):
        pass
    vis_g = dg.get("visibleTexts") or []
    for i, t in enumerate(vis_g):
        if any(k in t for k in ("确定", "是", "赠送", "给予", "确认")):
            cand_idx = i
            break
    log(f"  give visibleTexts={vis_g} 确认候选序号={cand_idx}")
    if cand_idx is not None:
        # activeOptions 可能比 visible 少首项;两个序号都试(先 visible 序号钳到 options 范围)
        nopts = len(dg.get("options") or [])
        for trial in {min(cand_idx, nopts - 1) if nopts else cand_idx, cand_idx}:
            if trial < 0 or (nopts and trial >= nopts):
                continue
            cmd("dialogue_option", {"index": trial})
            time.sleep(2)
            shot(f"give_click_{trial}")
            dnow = dlg_state(f"give_state_after_click_{trial}")
            if not dnow.get("active"):
                break
            if count_of(bag(), 6071014) != n0:
                break
    else:
        log("  未在 visibleTexts 找到确认类选项,截图人工看")
    time.sleep(1)
    n1 = count_of(bag(), 6071014)
    results["give_counts"] = {"before": n0, "after": n1}
    log(f"推荐信数量 {n0} -> {n1}")
    cmd("dialogue_close")
    time.sleep(0.8)

    # 4) 战斗:无敌 -> 开战 -> 轮询技能直到控制器就绪 -> 退出回地图
    cmd("god")
    cmd("battle_start", {"unitID": uid})
    skill_ok = False
    for i in range(18):
        time.sleep(2)
        s = state()
        log(f"  battle poll {i}: active={s.get('battleActive')} inMap={s.get('inMap')} scene={s.get('scene')}")
        if s.get("battleActive"):
            r = cmd("battle_skill", {"type": 1})
            if r.get("ok"):
                skill_ok = True
                results["battle_skill_left"] = r
                break
    shot("battle_skill_try")
    time.sleep(2)
    shot("battle_after_skill")
    results["battle_skill_ok"] = skill_ok
    r = cmd("battle_exit")
    results["battle_exit"] = r
    back = False
    for i in range(20):
        time.sleep(1.5)
        s = state()
        log(f"  exit poll {i}: battle={s.get('battleActive')} inMap={s.get('inMap')} scene={s.get('scene')}")
        if s.get("inMap"):
            back = True
            break
    results["battle_back_in_map"] = back
    shot("battle_done")

    out = OUT_DIR / "probe3_latest.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"结果存 {out}")
    return 0


def opts_give(d):
    return d.get("options") or []


if __name__ == "__main__":
    sys.exit(main())
