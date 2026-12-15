"""动作函数：移动 / 点击 / 对话推进 / 战斗 / 灵气扫描 / 截图。

约定：每个动作内部都先读屏（ui_snapshot / state）再决定，不盲点。
"""
from __future__ import annotations

import time

from .bridge import COMPANION_ROOT, cmd, state
from .screen import dump, find_button, read_anima


# ---------------------------------------------------------------- 移动
def go(x: int, y: int, timeout_s: int = 60) -> str:
    """path_check 预检 → move_to → 等 movement.status 变为 arrived/failed。返回状态字符串。"""
    pc = cmd("path_check", {"x": x, "y": y})
    print("path_check", pc.get("data"))
    time.sleep(1.2)
    mv = cmd("move_to", {"x": x, "y": y})
    print("move_to", mv.get("ok"), mv.get("error"))
    for _ in range(timeout_s):
        time.sleep(1)
        m = state().get("movement") or {}
        if m.get("status") in ("arrived", "failed"):
            p = state().get("player") or {}
            print("status", m.get("status"), "xy", p.get("x"), p.get("y"))
            return m.get("status")
    print("timeout")
    return "timeout"


# ---------------------------------------------------------------- 点击
def click_element(el: dict) -> dict:
    r = cmd("ui_click", {
        "uiType": el.get("uiType"), "path": el.get("path"),
        "text": el.get("text"), "kind": el.get("kind"),
    })
    print("click:", r.get("ok"), r.get("error"))
    return r


def click_text(text: str, path: str | None = None) -> int:
    el = find_button(text, path)
    if not el:
        print("NOT_FOUND", text, path)
        return 2
    print("target:", el)
    click_element(el)
    return 0


# ---------------------------------------------------------------- 推进
KEYWORD_BUTTONS = ("确定", "开始战斗", "进入", "继续", "投宿")


def adv(n: int = 8):
    """反复读屏点推进类按钮（确定/开始战斗/进入/继续/投宿），直到没有可点或出现选项。"""
    for i in range(n):
        target = None
        for kw in KEYWORD_BUTTONS:
            el = find_button(kw)
            if el:
                target = el
                break
        if not target:
            print(f"adv stop: no more keyword buttons (after {i})")
            break
        print(f"adv#{i} click {target.get('text')!r} @ {target.get('path')}")
        click_element(target)
        time.sleep(2.2)
    dump("after_adv")


TALK_ORDER = ("确定", "继续", "前往", "调查", "查看", "进入")


def talk(n: int = 20):
    """推进剧情对话：有选项按偏好选（无匹配选第 1 项）；无选项点 G:btnNext；直到对话结束。
    遇到「本月时间不足/是否跳过本月」弹窗会自动点「是」。"""
    for i in range(n):
        # 先处理月不足弹窗（会挡住对话推进）
        snap = (cmd("ui_snapshot").get("data") or {})
        popup = None
        for u in snap.get("uis") or []:
            for e in u.get("elements") or []:
                if (e.get("active") and e.get("interactable") and e.get("text") == "是"
                        and (e.get("path") or "").endswith("G:imgBg/G:btn1")):
                    popup = {"uiType": u.get("type"), **e}
                    break
            if popup:
                break
        if popup:
            print("talk: [月不足弹窗] 点 是 跳过本月")
            click_element(popup)
            time.sleep(1.8)
            continue
        d = (cmd("dialogue_state").get("data") or {})
        if not d.get("active"):
            print(f"talk end at {i}")
            break
        vis = d.get("visibleTexts") or []
        if vis:
            hit = None
            for kw in TALK_ORDER:
                for j, t in enumerate(vis):
                    if kw in t:
                        hit = (j, t)
                        break
                if hit:
                    break
            if hit is None:
                hit = (0, vis[0])
            print(f"talk#{i} option[{hit[0]}] {hit[1]!r} (from {vis})")
            r = cmd("dialogue_option", {"index": hit[0]})
        else:
            el = find_button("", "G:btnNext")
            if not el:
                print(f"talk#{i} no btnNext, text={str(d.get('uiText'))[:60]!r}")
                break
            print(f"talk#{i} next: {str(d.get('uiText'))[:60]!r}")
            click_element(el)
            time.sleep(1.6)
            continue
        print("   ->", r.get("ok"), r.get("error"))
        time.sleep(1.6)


# ---------------------------------------------------------------- 战斗
def fight(n: int = 40):
    """技能左右槽轮换，直到场景离开 Battle 或 isBattle=false。"""
    for i in range(n):
        d = (cmd("battle_diag").get("data") or {})
        s = state()
        if s.get("scene") != "Battle" or not d.get("isBattle", False):
            print(f"fight end at round {i}: scene={s.get('scene')} isBattle={d.get('isBattle')} hp={(s.get('player') or {}).get('hp')}")
            return
        r = cmd("battle_skill", {"type": 1 + (i % 2)})
        print(f"round{i} skill{r.get('ok')} {r.get('error')}")
        time.sleep(1.6)
    print("fight still ongoing after", n)


# ---------------------------------------------------------------- 灵气扫描
def wait_unblocked(tries: int = 10) -> bool:
    """等待 UI 解除阻挡；遇到「本月时间不足」弹窗自动点「是」跳过本月。其它阻挡返回 False。"""
    for _ in range(tries):
        s = state()
        if s.get("inMap") and not s.get("uiBlocking"):
            return True
        snap = (cmd("ui_snapshot").get("data") or {})
        skipped = False
        for u in snap.get("uis") or []:
            for e in u.get("elements") or []:
                if (e.get("active") and e.get("interactable")
                        and (e.get("path") or "").endswith("G:imgBg/G:btn1")
                        and e.get("text") == "是"):
                    print("   [月不足弹窗] 点 是 跳过本月")
                    cmd("ui_click", {"uiType": u.get("type"), "path": e.get("path"), "text": e.get("text"), "kind": e.get("kind")})
                    skipped = True
                    break
            if skipped:
                break
        time.sleep(2.0 if skipped else 0.5)
    return False


def scan(cx: int, cy: int, rmax: int = 6, thresh: int = 20, max_tiles: int = 0):
    """从 (cx,cy) 按曼哈顿环向外逐格走，读 HUD「灵气」值；找到 >= thresh 停下。

    max_tiles>0 时最多走 max_tiles 格（用于分批）。
    """
    pts = [(x, y) for x in range(cx - rmax, cx + rmax + 1) for y in range(cy - rmax, cy + rmax + 1)
           if 0 < abs(x - cx) + abs(y - cy) <= rmax]
    pts.sort(key=lambda p: (abs(p[0] - cx) + abs(p[1] - cy), p[0], p[1]))
    vals = []
    for (x, y) in pts:
        if max_tiles and len(vals) >= max_tiles:
            print(f"达到分批上限 {max_tiles},停止")
            break
        if not wait_unblocked():
            print(f"BLOCKED before ({x},{y}) — 有非月不足的 UI 阻挡,停止扫描")
            break
        mv = cmd("move_to", {"x": x, "y": y})
        if not mv.get("ok"):
            print(f"({x},{y}) move rejected {mv.get('error')}")
            continue
        if not wait_unblocked():
            print(f"BLOCKED after move to ({x},{y}) — 停止扫描")
            break
        landed = False
        for _ in range(30):
            p = (state().get("player") or {})
            if p.get("x") == x and p.get("y") == y:
                landed = True
                break
            time.sleep(0.5)
        if not landed:
            print(f"({x},{y}) 未落到目标格,跳过")
            continue
        a = read_anima()
        vals.append((x, y, a))
        print(f"({x},{y}) 灵气={a}", flush=True)
        if a is not None and a >= thresh:
            print(f"FOUND ({x},{y}) 灵气={a}")
            break
    if vals:
        best = max(vals, key=lambda v: v[2] if v[2] is not None else -1)
        print("best:", best, "top5:", sorted(vals, key=lambda v: -(v[2] if v[2] is not None else -1))[:5])


# ---------------------------------------------------------------- 截图
def shot(name: str = "ctl_shot"):
    """临时把游戏切到前台截整屏到 debug_shots/<name>.png，截完还原前台（不设 topmost）。"""
    import ctypes
    from pathlib import Path

    import pyautogui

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
    prev_fg = user32.GetForegroundWindow()
    if found:
        hwnd = found[0]
        user32.ShowWindow(hwnd, 9)
        # 只临时切前台，不设 topmost；截完把前台还给原来的窗口
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        time.sleep(0.05)
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        time.sleep(0.6)
    p = Path(COMPANION_ROOT) / "debug_shots" / f"{name}.png"
    pyautogui.screenshot(str(p))
    print("shot", p)
    if found and prev_fg:
        try:
            user32.SetForegroundWindow(prev_fg)
        except Exception:
            pass
    return p


def watch(every: float = 2, times: int = 5):
    for i in range(times):
        dump(f"w{i}")
        time.sleep(every)
