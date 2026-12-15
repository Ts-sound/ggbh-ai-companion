#!/usr/bin/env python
"""像真人一样玩:observe(state+ui_snapshot+dialogue_state+probe_quests+scene_snapshot)
->按读到的任务目的地/对话文字/按钮清单 decide->act->再 observe。禁止盲点。
本轮目标:推进主线「前往太行山」(由 probe_quests 读到,不是写死的)。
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
R: dict = {"steps": []}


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


def cmd(t, a=None, timeout=30):
    try:
        return httpx.post(f"{BRIDGE}/command", json={"id": f"play-{int(time.time()*1000)}", "type": t, "args": a or {}}, timeout=timeout).json()
    except Exception as ex:
        log(f"cmd {t} 异常: {ex}")
        return {"ok": False, "error": str(ex)}


def state():
    try:
        return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}
    except Exception:
        return {}


def shot(n):
    activate()
    p = OUT / f"play_{n}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def observe(tag):
    """结构化读屏:状态+界面元素+对话+任务+场景。只读。"""
    st = state()
    dlg = (cmd("dialogue_state").get("data") or {})
    snap = (cmd("ui_snapshot").get("data") or {})
    quests = (cmd("probe_quests").get("data") or {}).get("quests") or []
    scene = (cmd("scene_snapshot", {"radius": 6}).get("data") or {})
    obs = {
        "tag": tag,
        "state": {k: st.get(k) for k in ("inMap", "uiBlocking", "battleActive", "dialogueActive", "scene", "player", "movement")},
        "dialogue": {"active": dlg.get("active"), "uiText": dlg.get("uiText"), "visibleTexts": dlg.get("visibleTexts")},
        "uis": snap.get("uis") or [],
        "quests": quests,
        "scene": {"buildAtPoint": scene.get("buildAtPoint"), "builds": scene.get("builds"), "units": scene.get("units")},
    }
    pl = obs["state"].get("player") or {}
    log(f"[OBS {tag}] 玩家=({pl.get('x')},{pl.get('y')}) hp={pl.get('hp')}/{pl.get('hpMax')} blocking={obs['state'].get('uiBlocking')} battle={obs['state'].get('battleActive')} dlg={dlg.get('active')}")
    for q in quests:
        log(f"[OBS {tag}] 任务: {q.get('confName')} 进度={q.get('curValue')}/{q.get('maxValue')} dest=({q.get('destX')},{q.get('destY')}) hasDest={q.get('hasDestination')}")
    if dlg.get("active"):
        log(f"[OBS {tag}] 对话台词: {str(dlg.get('uiText'))[:120]!r} 选项={dlg.get('visibleTexts')}")
    for u in obs["uis"]:
        clickables = [e for e in (u.get("elements") or []) if e.get("active") and e.get("interactable")]
        interesting = [e for e in clickables if (e.get("text") or "") not in ("",)]
        if interesting:
            log(f"[OBS {tag}] UI按钮: {[(e.get('text'), e.get('path')) for e in interesting][:12]}")
    blds = scene.get("builds") or []
    for b in blds[:6]:
        log(f"[OBS {tag}] 附近建筑: {b.get('name')} ({b.get('x')},{b.get('y')}) dist={b.get('dist')} 子建筑={[s.get('name') for s in (b.get('subs') or [])]}")
    R["steps"].append({k: obs[k] for k in ("tag", "state", "dialogue", "quests")})
    return obs


def find_button(obs, keywords):
    for u in obs["uis"]:
        for e in (u.get("elements") or []):
            if e.get("kind") == "button" and e.get("active") and e.get("interactable") and any(k in (e.get("text") or "") for k in keywords):
                return {"uiType": u.get("type"), **e}
    return None


def find_next_button(obs):
    for u in obs["uis"]:
        for e in (u.get("elements") or []):
            if e.get("kind") == "button" and e.get("active") and e.get("interactable") and (e.get("path") or "").endswith("G:btnNext"):
                return {"uiType": u.get("type"), **e}
    return None


def click(el):
    log(f"[DECIDE] 点清单元素 path={el.get('path')} text={el.get('text')!r}")
    r = cmd("ui_click", {"uiType": el.get("uiType"), "path": el.get("path"), "text": el.get("text"), "kind": el.get("kind")})
    log(f"[ACT] ui_click ok={r.get('ok')} err={r.get('error')}")
    return r


def wait_ready(sec=30):
    for _ in range(sec):
        s = state()
        if s.get("inMap") and not s.get("uiBlocking"):
            return True
        time.sleep(1)
    return False


def move_and_wait(x, y):
    log(f"[DECIDE] 任务目的地=({x},{y}),先 path_check 预检")
    pc = cmd("path_check", {"x": x, "y": y})
    log(f"path_check={pc.get('data')}")
    time.sleep(1.5)
    mv = cmd("move_to", {"x": x, "y": y})
    log(f"move_to ok={mv.get('ok')}")
    for i in range(60):
        time.sleep(1)
        s = state()
        m = s.get("movement") or {}
        if m.get("status") in ("arrived", "failed"):
            log(f"移动结果 status={m.get('status')} player={s.get('player')}")
            return m.get("status")
    return "timeout"


def main():
    wait_ready()
    obs = observe("start")
    if obs["dialogue"].get("active"):
        cmd("dialogue_close"); time.sleep(1); obs = observe("close_start_dialogue")

    # 主线决策:有目的地就去目的地(读自任务,非写死)
    dest = None
    for q in obs["quests"]:
        if q.get("hasDestination"):
            dest = (q["destX"], q["destY"])
            log(f"[DECIDE] 主线任务 {q.get('confName')} 有目的地 {dest},前往")
            break
    if not dest:
        log("没有带目的地的任务,停下汇报"); return 0
    res = move_and_wait(*dest)
    time.sleep(2)
    obs = observe("at_destination")
    shot("at_destination")

    # 到达后循环读屏推进:对话选项/确定按钮/btnNext/战斗 开始按钮,直到任务进度变化或无事可做
    last_key = None
    stable = 0
    for i in range(30):
        time.sleep(1.8)
        obs = observe(f"loop{i}")
        key = (obs["dialogue"].get("uiText"), tuple(obs["dialogue"].get("visibleTexts") or []), obs["state"].get("battleActive"))
        stable = stable + 1 if key == last_key else 0
        last_key = key

        # 战斗中:清单里有「开始战斗」就点;inputCtrl 就绪后放技能(沿用已验链)
        dg = (cmd("battle_diag").get("data") or {})
        if dg.get("inputCtrlNull") is False:
            el = find_button(obs, ("开始战斗",))
            if el:
                click(el); time.sleep(2); continue
            for t in (1, 2):
                r = cmd("battle_skill", {"type": t})
                log(f"[ACT] battle_skill{t} ok={r.get('ok')}")
                time.sleep(1.5)
            obs2 = observe(f"loop{i}_after_skills")
            if obs2["state"].get("battleActive"):
                r = cmd("battle_exit"); log(f"[ACT] battle_exit ok={r.get('ok')}")
            continue

        vis = obs["dialogue"].get("visibleTexts") or []
        if obs["dialogue"].get("active") and vis:
            # 选项优先选与任务/剧情推进相关的文字;“确定”最优先
            order = ["确定", "继续", "前往", "调查", "查看", "是"]
            hit = None
            for kw in order:
                for j, t in enumerate(vis):
                    if kw in t:
                        hit = (j, t); break
                if hit: break
            if hit is None:
                hit = (0, vis[0])
            log(f"[DECIDE] 对话选项清单={vis},选第{hit[0]}项 {hit[1]!r}")
            cmd("dialogue_option", {"index": hit[0]})
            time.sleep(1.2)
            continue

        el = find_button(obs, ("确定", "开始战斗", "进入", "继续"))
        if el:
            click(el); time.sleep(1.5); continue

        if obs["dialogue"].get("active"):
            nxt = find_next_button(obs)
            if nxt and stable >= 2:
                log("[DECIDE] 纯文本台词已稳定且清单有 btnNext,推进")
                click(nxt); time.sleep(1.2); continue
            if stable >= 6:
                shot(f"stuck_{i}")
                log("[DECIDE] 台词停滞且清单无推进元素,截图停下")
                break
            continue

        # 无对话无战斗:检查任务进度是否变化、附近是否有新单位(妖怪)
        qs = obs["quests"]
        prog = [(q.get("confName"), q.get("curValue"), q.get("maxValue")) for q in qs]
        log(f"[OBS loop{i}] 任务进度={prog} 场景单位={[u.get('unitID') for u in (obs['scene'].get('units') or [])]}")
        if stable >= 4:
            shot(f"done_{i}")
            log("[DECIDE] 界面稳定无可执行元素,结束本轮汇报")
            break

    obs = observe("final")
    R["final_quests"] = obs["quests"]
    R["final_state"] = obs["state"]
    (OUT / "play_latest.json").write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    log(f"done 任务={obs['quests']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
