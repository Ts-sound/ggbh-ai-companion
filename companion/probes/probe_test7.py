#!/usr/bin/env python
"""第七轮:give 等打字完点下一句再确认;attack 相邻后等评估剧情,模板点「确定」进战斗,再技能+退出。全程读界面。"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import httpx
import numpy as np
import pyautogui

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BRIDGE = "http://127.0.0.1:18765"
OUT = Path(__file__).resolve().parent.parent / "debug_shots"
TPL = Path(__file__).resolve().parent.parent / "templates" / "battle_confirm.png"
R: dict = {}
UID = "WIasf7"


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def cmd(t, a=None):
    r = httpx.post(f"{BRIDGE}/command", json={"id": f"p7-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=10).json()
    log(f"{t} {a or {}} -> ok={r.get('ok')} err={r.get('error')} data={json.dumps(r.get('data'), ensure_ascii=False)[:300]}")
    return r


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def dstate():
    return (cmd("dialogue_state").get("data") or {})


def shot(n):
    p = OUT / f"probe7_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagcount(pid):
    items = (cmd("probe_bag").get("data") or {}).get("allProps") or []
    return sum(i["count"] for i in items if i["propsID"] == pid)


def find_tpl():
    tpl = cv2.imread(str(TPL), cv2.IMREAD_GRAYSCALE)
    img = np.asarray(pyautogui.screenshot().convert("L"))
    res = cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED)
    _, mx, _, loc = cv2.minMaxLoc(res)
    if mx >= 0.85:
        return (loc[0] + tpl.shape[1] // 2, loc[1] + tpl.shape[0] // 2), mx
    return None, mx


def click_tpl():
    pos, score = find_tpl()
    if pos:
        pyautogui.click(pos[0], pos[1])
        log(f"模板点击 battle_confirm @{pos} score={score:.2f}")
        return True
    return False


def wait_in_map(sec=30):
    for _ in range(sec):
        s = state()
        if s.get("inMap") and not s.get("uiBlocking"):
            return s
        time.sleep(1)
    return state()


def main():
    st = wait_in_map()
    log(f"start player={st.get('player')} battle={st.get('battleActive')}")
    if dstate().get("active"):
        cmd("dialogue_close"); time.sleep(1)

    # 1) give:等 6 秒打字 -> 点下一句(完成当前句) -> 再读;有选项点确认;无选项再点下一句
    n0 = bagcount(6071014)
    cmd("give_item", {"unitID": UID, "propsID": 6071014, "count": 1})
    time.sleep(6)
    clicks = []
    for i in range(10):
        d = dstate()
        vis = d.get("visibleTexts") or []
        log(f"  give{i}: active={d.get('active')} visible={vis} uiText={(d.get('uiText') or '')[:50]!r}")
        if not d.get("active"):
            break
        hit = None
        for j, t in enumerate(vis):
            if any(k in t for k in ("确定", "确认", "赠送", "给予")):
                hit = (j, t); break
        if hit:
            cmd("dialogue_option", {"index": hit[0]})
            clicks.append(hit)
            time.sleep(2)
            shot(f"give_click{i}")
            continue
        if click_tpl():
            clicks.append(("tpl", "battle_confirm"))
            time.sleep(2)
            continue
        cmd("dialogue_next"); time.sleep(2)
    n1 = bagcount(6071014)
    R["give"] = {"before": n0, "after": n1, "clicks": clicks}
    log(f"推荐信 {n0} -> {n1} clicks={clicks}")
    shot("give_done")
    if dstate().get("active"):
        cmd("dialogue_close"); time.sleep(1)

    # 2) attack:玩家已在 (15,6) 邻位;发 attack 后轮询:对话选项/模板确定/直接开战
    st = wait_in_map()
    log(f"attack 前 player={st.get('player')}")
    cmd("god")
    cmd("attack", {"unitID": UID})
    battle = False
    for i in range(24):
        time.sleep(2)
        s = state()
        dg = (cmd("battle_diag").get("data") or {})
        d = dstate()
        log(f"  atk{i}: battleFlag={s.get('battleActive')} inMap={s.get('inMap')} diag={dg} dlgActive={d.get('active')} visible={d.get('visibleTexts')}")
        if dg.get("inputCtrlNull") is False:
            battle = True
            break
        if d.get("active") and (d.get("visibleTexts") or []):
            vis = d["visibleTexts"]
            for j, t in enumerate(vis):
                if any(k in t for k in ("确定", "攻击", "战", "是")):
                    cmd("dialogue_option", {"index": j})
                    log(f"  点对话选项 {t!r}#{j}")
                    break
            time.sleep(1)
            continue
        if click_tpl():
            time.sleep(2)
            continue
        if d.get("active"):
            cmd("dialogue_next")
    R["battle_ready"] = battle
    shot("battle_ready" if battle else "battle_not_ready")
    if battle:
        r = cmd("battle_skill", {"type": 1})
        R["battle_skill_left"] = r
        time.sleep(2); shot("battle_skill_after")
        r = cmd("battle_skill", {"type": 2})
        R["battle_skill_right"] = r
        time.sleep(1.5); shot("battle_skill2_after")
        cmd("battle_exit")
        for i in range(16):
            time.sleep(1.5)
            if state().get("inMap"):
                R["battle_back_in_map"] = True
                break
    log(f"final={state()}")
    (OUT / "probe7_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"R={json.dumps(R, ensure_ascii=False)[:700]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
