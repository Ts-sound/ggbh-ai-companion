#!/usr/bin/env python
"""第五轮(screen-aware):give 长等打字完读选项再确认;走到 NPC 旁再 attack 并读界面反应。"""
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
UID = "WIasf7"


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def cmd(t, a=None):
    r = httpx.post(f"{BRIDGE}/command", json={"id": f"p5-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=10).json()
    log(f"{t} {a or {}} -> ok={r.get('ok')} err={r.get('error')} data={json.dumps(r.get('data'), ensure_ascii=False)[:350]}")
    return r


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def dstate():
    return (cmd("dialogue_state").get("data") or {})


def shot(n):
    p = OUT / f"probe5_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagcount(pid):
    items = (cmd("probe_bag").get("data") or {}).get("allProps") or []
    return sum(i["count"] for i in items if i["propsID"] == pid)


def wait_move(x, y, sec=25):
    cmd("move_to", {"x": x, "y": y})
    for _ in range(sec):
        time.sleep(1)
        mv = state().get("movement") or {}
        if mv.get("status") in ("arrived", "failed"):
            log(f"  move -> {mv}")
            return mv.get("status")
    return "timeout"


def main():
    st = state()
    log(f"start player={st.get('player')}")

    # 1) give:发出后逐秒读界面,等选项按钮出现(等打字完),按画面文字点确认
    n0 = bagcount(6071014)
    cmd("give_item", {"unitID": UID, "propsID": 6071014, "count": 1})
    clicked = None
    for i in range(12):
        time.sleep(1)
        d = dstate()
        vis = d.get("visibleTexts") or []
        log(f"  give poll{i}: active={d.get('active')} visible={vis} uiText={(d.get('uiText') or '')[:60]!r}")
        if not d.get("active"):
            break
        if vis:
            for j, t in enumerate(vis):
                if any(k in t for k in ("确定", "确认", "赠送", "给予", "是", "好")):
                    cmd("dialogue_option", {"index": j})
                    clicked = (j, t)
                    break
            if clicked:
                break
    time.sleep(2)
    shot("give_confirm_after")
    d = dstate()
    log(f"  点后 state active={d.get('active')} uiText={(d.get('uiText') or '')[:80]!r} visible={d.get('visibleTexts')}")
    # 若还有下一句节点,推进到结束
    for i in range(4):
        if not d.get("active"):
            break
        if d.get("visibleTexts"):
            break
        cmd("dialogue_next"); time.sleep(1.2)
        d = dstate()
    n1 = bagcount(6071014)
    R["give_longwait"] = {"before": n0, "after": n1, "clicked": clicked}
    log(f"推荐信 {n0} -> {n1} clicked={clicked}")
    if d.get("active"):
        cmd("dialogue_close"); time.sleep(0.8)

    # 2) 走到 NPC 旁(先查 NPC 当前坐标)再 attack
    units = (cmd("probe_units", {"range": 9}).get("data") or {}).get("units") or []
    npc = next((u for u in units if u.get("unitID") == UID), None)
    log(f"NPC 当前: {npc}")
    if npc:
        cmd("god")
        tx, ty = npc["x"], npc["y"]
        r = wait_move(tx, ty)
        if r != "arrived":
            # 退一步到邻格
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if wait_move(tx + dx, ty + dy, 12) == "arrived":
                    break
        log(f"玩家现在: {state().get('player')}")
        cmd("attack", {"unitID": UID})
        for i in range(10):
            time.sleep(1.5)
            s = state()
            dg = cmd("battle_diag").get("data") or {}
            d = dstate()
            log(f"  atk poll{i}: battle={s.get('battleActive')} diag={dg} dialogueActive={d.get('active')} uiText={(d.get('uiText') or '')[:50]!r} visible={d.get('visibleTexts')}")
            if s.get("battleActive"):
                R["battle_from_attack"] = True
                # 技能轮询
                for k in range(15):
                    r2 = cmd("battle_skill", {"type": 1})
                    if r2.get("ok"):
                        R["battle_skill_left"] = r2
                        break
                    time.sleep(2)
                shot("battle_from_attack")
                time.sleep(1.5)
                shot("battle_from_attack2")
                break
            if d.get("active") and (d.get("visibleTexts") or []):
                vis = d["visibleTexts"]
                for j, t in enumerate(vis):
                    if any(k in t for k in ("攻击", "确定", "是", "战")):
                        log(f"  对话中发现选项 {t!r},点击序号 {j}")
                        cmd("dialogue_option", {"index": j})
                        break
                time.sleep(1.5)
            if i == 9:
                shot("attack_no_battle")
    else:
        R["attack"] = "no_npc"

    s = state()
    if s.get("battleActive"):
        cmd("battle_exit")
        for i in range(16):
            time.sleep(1.5)
            if state().get("inMap"):
                R["battle_back_in_map"] = True
                break
    log(f"final state={state()}")
    (OUT / "probe5_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
