#!/usr/bin/env python
"""第六轮:give 等到「确定」按钮出现再点并验数量;走到 NPC 旁 attack 并读界面处理确认/开战。"""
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
    r = httpx.post(f"{BRIDGE}/command", json={"id": f"p6-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=10).json()
    log(f"{t} {a or {}} -> ok={r.get('ok')} err={r.get('error')} data={json.dumps(r.get('data'), ensure_ascii=False)[:300]}")
    return r


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def dstate():
    return (cmd("dialogue_state").get("data") or {})


def shot(n):
    p = OUT / f"probe6_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagcount(pid):
    items = (cmd("probe_bag").get("data") or {}).get("allProps") or []
    return sum(i["count"] for i in items if i["propsID"] == pid)


def wait_in_map(sec=30):
    for _ in range(sec):
        s = state()
        if s.get("inMap") and s.get("player"):
            # 等阻挡解除
            if not s.get("uiBlocking"):
                return s
        time.sleep(1)
    return state()


def find_visible(d, keywords):
    for j, t in enumerate(d.get("visibleTexts") or []):
        if any(k in t for k in keywords):
            return j, t
    return None, None


def main():
    st = wait_in_map()
    log(f"start player={st.get('player')}")
    # 若有残留对话先关
    if dstate().get("active"):
        cmd("dialogue_close"); time.sleep(1)

    # 1) give 完整确认
    n0 = bagcount(6071014)
    cmd("give_item", {"unitID": UID, "propsID": 6071014, "count": 1})
    clicks = []
    done = False
    for i in range(20):
        time.sleep(1.2)
        d = dstate()
        vis = d.get("visibleTexts") or []
        log(f"  give poll{i}: active={d.get('active')} visible={vis}")
        if not d.get("active"):
            done = True
            break
        j, t = find_visible(d, ["确定", "确认", "赠送", "给予"])
        if j is not None:
            cmd("dialogue_option", {"index": j})
            clicks.append((j, t))
            time.sleep(1.5)
            shot(f"give_clicked_{i}")
    time.sleep(1)
    n1 = bagcount(6071014)
    R["give"] = {"before": n0, "after": n1, "clicks": clicks, "dialogue_done": done}
    log(f"推荐信 {n0} -> {n1} clicks={clicks}")
    d = dstate()
    if d.get("active"):
        cmd("dialogue_close"); time.sleep(0.8)
    shot("give_final")

    # 2) attack:走到 NPC 旁
    st = wait_in_map()
    units = (cmd("probe_units", {"range": 9}).get("data") or {}).get("units") or []
    npc = next((u for u in units if u.get("unitID") == UID), None)
    log(f"NPC={npc} player={st.get('player')}")
    if npc:
        cmd("god")
        def try_move(x, y):
            cmd("move_to", {"x": x, "y": y})
            for _ in range(20):
                time.sleep(1)
                mv = state().get("movement") or {}
                if mv.get("status") in ("arrived", "failed"):
                    return mv.get("status")
            return "timeout"
        path = [(npc["x"], npc["y"]), (npc["x"] + 1, npc["y"]), (npc["x"] - 1, npc["y"]), (npc["x"], npc["y"] + 1), (npc["x"], npc["y"] - 1)]
        moved = None
        for (x, y) in path:
            if try_move(x, y) == "arrived":
                moved = (x, y); break
        log(f"移动到 {moved}, player={state().get('player')}")
        cmd("attack", {"unitID": UID})
        battle = False
        for i in range(14):
            time.sleep(1.5)
            s = state()
            dg = (cmd("battle_diag").get("data") or {})
            d = dstate()
            log(f"  atk poll{i}: battle={s.get('battleActive')} diag={dg} dlg={d.get('active')} visible={d.get('visibleTexts')} uiText={(d.get('uiText') or '')[:40]!r}")
            if s.get("battleActive"):
                battle = True
                break
            if d.get("active") and (d.get("visibleTexts") or []):
                j, t = find_visible(d, ["攻击", "战斗", "确定", "是"])
                if j is not None:
                    log(f"  点击对话选项 {t!r}#{j}")
                    cmd("dialogue_option", {"index": j})
                    time.sleep(1.5)
        R["battle_from_attack"] = battle
        if battle:
            for k in range(15):
                r2 = cmd("battle_skill", {"type": 1})
                if r2.get("ok"):
                    R["battle_skill_left"] = r2
                    break
                time.sleep(2)
            shot("battle")
            time.sleep(1.5); shot("battle2")
            cmd("battle_exit")
            for i in range(16):
                time.sleep(1.5)
                if state().get("inMap"):
                    R["battle_back_in_map"] = True
                    break
        else:
            shot("attack_no_battle")
            if dstate().get("active"):
                cmd("dialogue_close")
    log(f"final={state()}")
    (OUT / "probe6_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"R={json.dumps(R, ensure_ascii=False)[:600]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
