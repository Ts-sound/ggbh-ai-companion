#!/usr/bin/env python
"""第四轮(screen-aware):每步先读界面(dialogue_state 的 uiText/visibleTexts)再决定动作。
1) chat 深读后按画面文字选选项;2) give 后连读连点下一句直到选项出现再确认;3) attack 正规开战+诊断+技能+退出。"""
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
OUT = Path(__file__).resolve().parent.parent / "debug_shots"
R: dict = {}


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def cmd(t, a=None):
    r = httpx.post(f"{BRIDGE}/command", json={"id": f"p4-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=10).json()
    log(f"{t} {a or {}} -> ok={r.get('ok')} err={r.get('error')} data={json.dumps(r.get('data'), ensure_ascii=False)[:400]}")
    return r


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def dstate():
    d = (cmd("dialogue_state").get("data") or {})
    return d


def shot(n):
    p = OUT / f"probe4_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagcount(pid):
    items = (cmd("probe_bag").get("data") or {}).get("allProps") or []
    return sum(i["count"] for i in items if i["propsID"] == pid)


def pick_by_visible(d, keywords):
    """按画面按钮文字在 visibleTexts 里找序号;activeOptions 同序号即目标。找不到返回 None。"""
    vis = d.get("visibleTexts") or []
    for i, t in enumerate(vis):
        if any(k in t for k in keywords):
            return i
    return None


def main():
    units = (cmd("probe_units", {"range": 6}).get("data") or {}).get("units") or []
    npc = next((u for u in units if u.get("unitID") == "WIasf7"), None) or next((u for u in units if not u.get("isPlayer") and not u.get("isDie")), None)
    if not npc:
        log("无 NPC"); return 1
    uid = npc["unitID"]
    log(f"目标 NPC {uid} at ({npc.get('x')},{npc.get('y')}) 玩家在 {state().get('player')}")

    # 1) chat:读界面 -> 按文字选「立场」-> 读新界面 -> 连点下一句直到结束/无选项 -> 关
    cmd("chat", {"unitID": uid})
    time.sleep(2.5)
    d = dstate(); R["chat1"] = d; shot("chat1")
    idx = pick_by_visible(d, ["立场"])
    log(f"画面选项={d.get('visibleTexts')} uiText={d.get('uiText')!r} -> 立场序号={idx}")
    if idx is not None:
        cmd("dialogue_option", {"index": idx})
        time.sleep(2)
        d = dstate(); R["chat2_after_pick"] = d; shot("chat2")
        log(f"选后 uiText={d.get('uiText')!r} visible={d.get('visibleTexts')}")
    for i in range(6):
        d = dstate()
        if not d.get("active"):
            log("对话已结束"); break
        if d.get("visibleTexts"):
            log(f"  第{i}轮仍有选项 {d.get('visibleTexts')},停下先看(不盲点)"); break
        cmd("dialogue_next"); time.sleep(1.5)
    d = dstate(); R["chat_final"] = d
    if d.get("active"):
        cmd("dialogue_close"); time.sleep(0.8)
        R["chat_after_close"] = dstate()

    # 2) give:读界面循环推进到确认选项出现
    n0 = bagcount(6071014)
    cmd("give_item", {"unitID": uid, "propsID": 6071014, "count": 1})
    time.sleep(2)
    confirmed = False
    for i in range(8):
        d = dstate()
        log(f"  give 第{i}轮 uiText={d.get('uiText')!r} visible={d.get('visibleTexts')} active={d.get('active')}")
        if not d.get("active"):
            break
        idx = pick_by_visible(d, ["确定", "确认", "赠送", "给予", "是的"])
        if idx is not None:
            log(f"  找到确认选项 序号={idx} 文字={d['visibleTexts'][idx]!r},点击 activeOptions[{idx}]")
            cmd("dialogue_option", {"index": idx})
            time.sleep(2)
            confirmed = True
            break
        cmd("dialogue_next"); time.sleep(1.2)
    shot("give_after")
    n1 = bagcount(6071014)
    R["give"] = {"before": n0, "after": n1, "confirmed_click": confirmed}
    log(f"推荐信 {n0} -> {n1} confirmed={confirmed}")
    d = dstate()
    if d.get("active"):
        cmd("dialogue_close"); time.sleep(0.8)

    # 3) attack 正规开战
    cmd("god")
    r = cmd("attack", {"unitID": uid})
    R["attack"] = r
    skill_ok = False
    for i in range(20):
        time.sleep(2)
        s = state()
        dg = cmd("battle_diag").get("data") or {}
        log(f"  battle poll{i}: active={s.get('battleActive')} inMap={s.get('inMap')} diag={dg}")
        R[f"diag_{i}"] = dg
        if str(dg.get("inputCtrlNull")) == "False" or dg.get("inputCtrlNull") is False:
            r2 = cmd("battle_skill", {"type": 1})
            R["battle_skill_left"] = r2
            skill_ok = bool(r2.get("ok"))
            break
        if not s.get("battleActive") and i > 3:
            log("  战斗未启动,停"); break
    R["battle_skill_ok"] = skill_ok
    shot("battle")
    time.sleep(1.5); shot("battle2")
    r = cmd("battle_exit")
    R["battle_exit"] = r
    back = False
    for i in range(16):
        time.sleep(1.5)
        s = state()
        if s.get("inMap"):
            back = True; break
    R["battle_back_in_map"] = back
    log(f"退出回地图={back} state player={state().get('player')}")
    shot("battle_done")

    (OUT / "probe4_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    log("结果存 probe4_latest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
