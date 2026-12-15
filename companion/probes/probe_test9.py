#!/usr/bin/env python
"""第九轮:全部走接口点击(ui_click_text 按文字点 Button.onClick + dialogue_option),先读界面再动作。"""
from __future__ import annotations

import ctypes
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


def activate():
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    found = []

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = kernel32.OpenProcess(0x1000, False, pid.value)
        if not h:
            return True
        buf = ctypes.create_unicode_buffer(512)
        sz = ctypes.c_ulong(512)
        ok = kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz))
        kernel32.CloseHandle(h)
        if ok and "guigubahuang" in buf.value.lower():
            found.append(hwnd)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(cb), 0)
    if found:
        user32.SetForegroundWindow(found[0])
        time.sleep(0.5)
    return bool(found)


def cmd(t, a=None):
    r = httpx.post(f"{BRIDGE}/command", json={"id": f"p9-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=10).json()
    log(f"{t} {a or {}} -> ok={r.get('ok')} err={r.get('error')} data={json.dumps(r.get('data'), ensure_ascii=False)[:400]}")
    return r


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def dstate():
    return (cmd("dialogue_state").get("data") or {})


def shot(n):
    activate()
    p = OUT / f"probe9_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagcount(pid):
    items = (cmd("probe_bag").get("data") or {}).get("allProps") or []
    return sum(i["count"] for i in items if i["propsID"] == pid)


def wait_in_map(sec=30):
    for _ in range(sec):
        s = state()
        if s.get("inMap") and not s.get("uiBlocking"):
            return s
        time.sleep(1)
    return state()


def active_uis():
    uis = (cmd("ui_list").get("data") or {}).get("uis") or []
    return [u for u in uis if u.get("active")]


def main():
    st = wait_in_map()
    log(f"start player={st.get('player')}")
    au = active_uis()
    R["uis_at_start"] = au
    log(f"活跃UI: {json.dumps(au, ensure_ascii=False)[:600]}")
    if dstate().get("active"):
        cmd("dialogue_close"); time.sleep(1)

    # 1) give:接口点击确认
    n0 = bagcount(6071014)
    cmd("give_item", {"unitID": UID, "propsID": 6071014, "count": 1})
    t0 = time.time()
    next_done = False
    clicks = []
    for i in range(30):
        time.sleep(1.2)
        d = dstate()
        vis = d.get("visibleTexts") or []
        elapsed = int(time.time() - t0)
        log(f"  give{i} t={elapsed}s active={d.get('active')} visible={vis}")
        if not d.get("active"):
            # 可能切到了响应对话或结束;再读一次界面确认
            d2 = dstate()
            if not d2.get("active"):
                if clicks:
                    break
                if elapsed > 20:
                    break
                continue
            d = d2
            vis = d.get("visibleTexts") or []
        # 先用对话选项接口,再用通用按钮接口
        hit = next((j for j, t in enumerate(vis) if any(k in t for k in ("确定", "确认", "赠送", "给予"))), None)
        if hit is not None:
            cmd("dialogue_option", {"index": hit}); clicks.append(("option", hit)); time.sleep(1.5); continue
        r = cmd("ui_click_text", {"text": "确定"})
        if r.get("ok"):
            clicks.append(("ui_click", "确定")); time.sleep(1.5); continue
        if not next_done and elapsed >= 12:
            log("  提示句停留 12s,点下一句进入应答节点")
            cmd("dialogue_next"); next_done = True; time.sleep(1.5)
    shot("give_done")
    n1 = bagcount(6071014)
    R["give"] = {"before": n0, "after": n1, "clicks": clicks}
    log(f"推荐信 {n0} -> {n1} clicks={clicks}")
    if dstate().get("active"):
        cmd("dialogue_close"); time.sleep(0.8)

    # 2) attack 相邻接口开战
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
            log(f"  atk{i}: battle={s.get('battleActive')} scene={s.get('scene')} diag={dg}")
            if dg.get("inputCtrlNull") is False:
                battle = True
                break
            d = dstate()
            if d.get("active") and (d.get("visibleTexts") or []):
                vis = d["visibleTexts"]
                hit = next((j for j, t in enumerate(vis) if any(k in t for k in ("确定", "攻击", "战", "是"))), None)
                if hit is not None:
                    cmd("dialogue_option", {"index": hit})
                    log(f"  点对话选项#{hit}")
                    time.sleep(1.5)
                    continue
            r = cmd("ui_click_text", {"text": "确定"})
            if r.get("ok"):
                time.sleep(2)
                continue
            if i in (3, 8, 13):
                au = active_uis()
                R[f"uis_atk_{i}"] = au
                log(f"  活跃UI@{i}: {json.dumps(au, ensure_ascii=False)[:500]}")
                shot(f"atk_{i}")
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
    log(f"final={state()}")
    (OUT / "probe9_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"R={json.dumps(R, ensure_ascii=False)[:800]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
