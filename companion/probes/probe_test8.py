#!/usr/bin/env python
"""第八轮:每步先激活游戏窗口再截图/读界面/点击。give 长等读界面点确认;attack 相邻后模板点确定进战斗。"""
from __future__ import annotations

import ctypes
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


def activate():
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    found = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return True
        buf = ctypes.create_unicode_buffer(512)
        size = ctypes.c_ulong(512)
        ok = kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size))
        kernel32.CloseHandle(handle)
        if ok and "guigubahuang" in buf.value.lower():
            found.append(hwnd)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    if found:
        user32.SetForegroundWindow(found[0])
        time.sleep(0.6)
        return True
    return False


def cmd(t, a=None):
    r = httpx.post(f"{BRIDGE}/command", json={"id": f"p8-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=10).json()
    log(f"{t} {a or {}} -> ok={r.get('ok')} err={r.get('error')} data={json.dumps(r.get('data'), ensure_ascii=False)[:250]}")
    return r


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def dstate():
    return (cmd("dialogue_state").get("data") or {})


def shot(n):
    activate()
    p = OUT / f"probe8_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagcount(pid):
    items = (cmd("probe_bag").get("data") or {}).get("allProps") or []
    return sum(i["count"] for i in items if i["propsID"] == pid)


def find_tpl():
    activate()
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


def find_vis(d, kws):
    for j, t in enumerate(d.get("visibleTexts") or []):
        if any(k in t for k in kws):
            return j, t
    return None, None


def main():
    st = wait_in_map()
    log(f"start player={st.get('player')} battle={st.get('battleActive')}")
    if dstate().get("active"):
        cmd("dialogue_close"); time.sleep(1)

    # 1) give:长等读界面;提示句最多等 15s 没选项就点一次下一句(结束打字),之后只读不盲点,见确认才点
    n0 = bagcount(6071014)
    cmd("give_item", {"unitID": UID, "propsID": 6071014, "count": 1})
    t0 = time.time()
    next_clicked = False
    clicks = []
    inactive_streak = 0
    for i in range(36):
        time.sleep(1.2)
        d = dstate()
        vis = d.get("visibleTexts") or []
        elapsed = int(time.time() - t0)
        log(f"  give{i} t={elapsed}s active={d.get('active')} visible={vis}")
        if not d.get("active"):
            inactive_streak += 1
            if inactive_streak >= 3 and not clicks:
                log("  对话已结束且未点过确认(可能被跳过)")
                break
            if inactive_streak >= 2:
                break
            continue
        inactive_streak = 0
        j, t = find_vis(d, ["确定", "确认", "赠送", "给予"])
        if j is not None:
            cmd("dialogue_option", {"index": j})
            clicks.append((j, t))
            time.sleep(1.5)
            continue
        if not next_clicked and elapsed >= 15 and not vis:
            log("  提示句停留>15s 不动,点一次下一句结束打字")
            cmd("dialogue_next"); next_clicked = True
            time.sleep(1.5)
    shot("give_done")
    n1 = bagcount(6071014)
    R["give"] = {"before": n0, "after": n1, "clicks": clicks, "next_clicked": next_clicked}
    log(f"推荐信 {n0} -> {n1} clicks={clicks}")
    if dstate().get("active"):
        cmd("dialogue_close"); time.sleep(0.8)

    # 2) attack 相邻:先走到 NPC 邻格
    st = wait_in_map()
    units = (cmd("probe_units", {"range": 9}).get("data") or {}).get("units") or []
    npc = next((u for u in units if u.get("unitID") == UID), None)
    log(f"NPC={npc} player={st.get('player')}")
    if npc:
        cmd("god")

        def try_move(x, y):
            cmd("move_to", {"x": x, "y": y})
            for _ in range(18):
                time.sleep(1)
                mv = state().get("movement") or {}
                if mv.get("status") in ("arrived", "failed"):
                    return mv.get("status")
            return "timeout"

        for (x, y) in [(npc["x"] + 1, npc["y"]), (npc["x"], npc["y"] + 1), (npc["x"] - 1, npc["y"]), (npc["x"], npc["y"] - 1)]:
            if try_move(x, y) == "arrived":
                log(f"  到达邻格 ({x},{y})")
                break
        cmd("attack", {"unitID": UID})
        battle = False
        for i in range(30):
            time.sleep(2)
            s = state()
            dg = (cmd("battle_diag").get("data") or {})
            d = dstate()
            log(f"  atk{i}: battle={s.get('battleActive')} scene={s.get('scene')} diag={dg} dlg={d.get('active')} visible={d.get('visibleTexts')}")
            if dg.get("inputCtrlNull") is False:
                battle = True
                break
            if d.get("active") and (d.get("visibleTexts") or []):
                j, t = find_vis(d, ["确定", "攻击", "战", "是"])
                if j is not None:
                    cmd("dialogue_option", {"index": j})
                    log(f"  点对话选 {t!r}#{j}")
                    time.sleep(1.5)
                    continue
            if click_tpl():
                time.sleep(2)
                continue
            if d.get("active"):
                cmd("dialogue_next")
        R["battle_ready"] = battle
        shot("battle_ready" if battle else "battle_not_ready")
        if battle:
            r = cmd("battle_skill", {"type": 1}); R["skill_left"] = r
            time.sleep(2); shot("battle_skill1")
            r = cmd("battle_skill", {"type": 2}); R["skill_right"] = r
            time.sleep(1.5); shot("battle_skill2")
            cmd("battle_exit")
            for i in range(16):
                time.sleep(1.5)
                if state().get("inMap"):
                    R["battle_back_in_map"] = True
                    break
        else:
            if dstate().get("active"):
                cmd("dialogue_close")
    log(f"final={state()}")
    (OUT / "probe8_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"R={json.dumps(R, ensure_ascii=False)[:700]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
