#!/usr/bin/env python
"""第十轮:screen-aware 决策循环。
每一步先 observe()(state + dialogue_state + ui_snapshot 结构化可交互元素清单),
打印结构化界面摘要;decide() 只从清单里选 active&&interactable 的元素;
找不到明确可点元素就等待或停下截图,禁止盲点/模板点/盲发 dialogue_next。
"""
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
R: dict = {"observations": []}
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
    r = httpx.post(f"{BRIDGE}/command", json={"id": f"p10-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=15).json()
    return r


def raw_state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def observe(tag=""):
    """先结构化读屏:状态 + 对话 + 全部活跃UI可交互元素。只读,不动作。"""
    st = raw_state()
    dlg = (cmd("dialogue_state").get("data") or {})
    snap = (cmd("ui_snapshot").get("data") or {})
    obs = {
        "tag": tag,
        "state": {k: st.get(k) for k in ("inMap", "uiBlocking", "battleActive", "dialogueActive", "scene", "player", "movement")},
        "dialogue": {"active": dlg.get("active"), "uiText": dlg.get("uiText"), "visibleTexts": dlg.get("visibleTexts"), "options": dlg.get("options")},
        "uis": snap.get("uis") or [],
    }
    # 结构化摘要:每个活跃UI + 其可点元素(active&&interactable)
    lines = []
    for u in obs["uis"]:
        clickables = [e for e in (u.get("elements") or []) if e.get("active") and e.get("interactable")]
        lines.append(f"UI[{u.get('type')}] texts={u.get('texts')} clickable={[(e.get('kind'), e.get('text'), e.get('path')) for e in clickables]}")
    log(f"[OBS:{tag}] state.inMap={obs['state'].get('inMap')} blocking={obs['state'].get('uiBlocking')} battle={obs['state'].get('battleActive')} dlgActive={obs['state'].get('dialogueActive')}")
    log(f"[OBS:{tag}] dialogue.active={dlg.get('active')} uiText={str(dlg.get('uiText'))[:80]!r} visible={dlg.get('visibleTexts')}")
    for ln in lines:
        log(f"[OBS:{tag}] {ln[:900]}")
    R["observations"].append(obs)
    return obs


def find_button(obs, keywords):
    """从结构化清单里找可点按钮,返回元素 dict 或 None。"""
    for u in obs["uis"]:
        for e in (u.get("elements") or []):
            if e.get("kind") != "button" or not e.get("active") or not e.get("interactable"):
                continue
            if any(k in (e.get("text") or "") for k in keywords):
                return {"uiType": u.get("type"), **e}
    return None


def find_option(obs, keywords):
    vis = (obs["dialogue"] or {}).get("visibleTexts") or []
    for j, t in enumerate(vis):
        if any(k in t for k in keywords):
            return j, t
    return None


def click_element(el):
    log(f"[DECIDE] 点击清单元素 ui={el['uiType']} kind={el.get('kind')} path={el.get('path')} text={el.get('text')!r}")
    r = cmd("ui_click", {"uiType": el["uiType"], "path": el.get("path"), "text": el.get("text"), "kind": el.get("kind")})
    log(f"[ACT] ui_click -> ok={r.get('ok')} err={r.get('error')} data={r.get('data')}")
    return r


def shot(n):
    activate()
    p = OUT / f"probe10_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def bagcount(pid):
    items = (cmd("probe_bag").get("data") or {}).get("allProps") or []
    return sum(i["count"] for i in items if i["propsID"] == pid)


def wait_in_map(sec=40):
    for _ in range(sec):
        s = raw_state()
        if s.get("inMap") and not s.get("uiBlocking"):
            return s
        time.sleep(1)
    return raw_state()


def main():
    wait_in_map()
    obs = observe("start")
    if obs["dialogue"].get("active"):
        log("[DECIDE] 起始时对话已开,先关闭以免干扰 give 测试")
        cmd("dialogue_close")
        time.sleep(1)
        obs = observe("after_close_start")

    # ---- 1) give:纯观察驱动 ----
    n0 = bagcount(6071014)
    log(f"推荐信 before={n0}")
    r = cmd("give_item", {"unitID": UID, "propsID": 6071014, "count": 1})
    log(f"give_item -> ok={r.get('ok')} data={r.get('data')}")
    stable_same = 0
    last_text = None
    outcome = "timeout"
    for i in range(40):
        time.sleep(1.5)
        obs = observe(f"give{i}")
        opt = find_option(obs, ("确定", "确认", "赠送", "给予", "接受"))
        if opt is not None:
            idx, txt = opt
            log(f"[DECIDE] 对话选项清单中第{idx}项为 {txt!r},按清单点击 dialogue_option[{idx}]")
            cmd("dialogue_option", {"index": idx})
            time.sleep(1.5)
            stable_same = 0
            continue
        el = find_button(obs, ("确定", "确认", "赠送", "给予", "接受"))
        if el is not None:
            click_element(el)
            time.sleep(1.5)
            stable_same = 0
            continue
        dlg = obs["dialogue"]
        if dlg.get("active"):
            txt = dlg.get("uiText") or ""
            stable_same = stable_same + 1 if txt == last_text else 0
            last_text = txt
            log(f"[DECIDE] 对话进行中且无可点确认元素:仅等待(不盲点下一句);文本稳定计数={stable_same}")
            if stable_same >= 8:
                outcome = "stuck_pure_text"
                shot("give_stuck")
                log("[DECIDE] 纯文本节点长时间不动,停下截图待人工/视觉确认,不盲点")
                break
            continue
        # 无对话无按钮:可能已结束或切场景,复核背包
        n_now = bagcount(6071014)
        log(f"[OBS:give{i}] 界面无活跃对话/确认元素,当前推荐信={n_now}(before={n0})")
        if n_now != n0:
            outcome = "count_changed"
            break
        if i > 6:
            outcome = "ended_without_count_change"
            break
    shot("give_done")
    n1 = bagcount(6071014)
    R["give"] = {"before": n0, "after": n1, "outcome": outcome}
    log(f"give 结果: {n0} -> {n1}, outcome={outcome}")
    obs = observe("after_give")
    if obs["dialogue"].get("active"):
        cmd("dialogue_close")
        time.sleep(1)

    # ---- 2) attack:移动与开战同样先读状态清单 ----
    wait_in_map()
    obs = observe("pre_attack")
    units = (cmd("probe_units", {"range": 9}).get("data") or {}).get("units") or []
    npc = next((u for u in units if u.get("unitID") == UID), None)
    log(f"[OBS] NPC 清单中目标={npc};player={obs['state'].get('player')}")
    battle = False
    if npc:
        cmd("god")

        def try_move(x, y):
            log(f"[DECIDE] 目标邻格 ({x},{y}) 来自 NPC 坐标清单,发起 move_to")
            cmd("move_to", {"x": x, "y": y})
            for _ in range(18):
                time.sleep(1)
                mv = raw_state().get("movement") or {}
                if mv.get("status") in ("arrived", "failed"):
                    return mv.get("status")
            return "timeout"

        arrived = None
        for (x, y) in [(npc["x"] + 1, npc["y"]), (npc["x"], npc["y"] + 1), (npc["x"] - 1, npc["y"]), (npc["x"], npc["y"] - 1)]:
            if try_move(x, y) == "arrived":
                arrived = (x, y)
                break
        log(f"邻格到达情况 arrived={arrived}")
        if arrived:
            obs = observe("before_attack")
            log("[DECIDE] 已在 NPC 邻格且界面结构已读(见上 OBS),发起 attack")
            r = cmd("attack", {"unitID": UID})
            log(f"attack -> ok={r.get('ok')} data={r.get('data')}")
            stable_same = 0
            last_text = None
            for i in range(40):
                time.sleep(2)
                obs = observe(f"atk{i}")
                dg = (cmd("battle_diag").get("data") or {})
                log(f"[OBS:atk{i}] battle_diag={dg}")
                if dg.get("inputCtrlNull") is False:
                    battle = True
                    break
                opt = find_option(obs, ("确定", "确认", "攻击", "战斗", "是"))
                if opt is not None:
                    idx, txt = opt
                    log(f"[DECIDE] 对话选项第{idx}项 {txt!r},点击 dialogue_option[{idx}]")
                    cmd("dialogue_option", {"index": idx})
                    time.sleep(1.5)
                    continue
                el = find_button(obs, ("确定", "确认"))
                if el is not None:
                    click_element(el)
                    time.sleep(2)
                    continue
                dlg = obs["dialogue"]
                if dlg.get("active"):
                    txt = dlg.get("uiText") or ""
                    stable_same = stable_same + 1 if txt == last_text else 0
                    last_text = txt
                    log(f"[DECIDE] 剧情对话中无可点确认元素,等待;文本稳定计数={stable_same}")
                    if stable_same >= 6:
                        shot(f"atk_stuck_{i}")
                        log("[DECIDE] 剧情文本停滞且清单无可点元素,截图停下待确认,不盲点")
                        break
                    continue
                log(f"[DECIDE] atk{i} 清单无对话选项/确定按钮且未进战斗,继续等待观察")
    R["battle_ready"] = battle
    shot("battle_ready" if battle else "battle_not_ready")
    if battle:
        r = cmd("battle_skill", {"type": 1})
        R["skill_left"] = r
        log(f"battle_skill left -> {r}")
        time.sleep(2)
        obs = observe("after_skill1")
        r = cmd("battle_skill", {"type": 2})
        R["skill_right"] = r
        log(f"battle_skill right -> {r}")
        time.sleep(1.5)
        obs = observe("before_battle_exit")
        r = cmd("battle_exit")
        log(f"battle_exit -> {r}")
        for i in range(16):
            time.sleep(1.5)
            if raw_state().get("inMap"):
                R["battle_back_in_map"] = True
                break
    R["final_state"] = raw_state()
    (OUT / "probe10_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    log(f"done give={R.get('give')} battle_ready={battle}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
