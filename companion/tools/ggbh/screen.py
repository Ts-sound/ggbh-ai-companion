"""结构化读屏（只读）：状态 / 对话 / 界面可交互元素 / 任务 / 场景 / HUD 读数。

所有决策都先经过这里的数据——禁止盲点、禁止凭记忆猜界面。
"""
from __future__ import annotations

import json

from .bridge import cmd, state


def snapshot() -> dict:
    return (cmd("ui_snapshot").get("data") or {})


def uis() -> list:
    return snapshot().get("uis") or []


def hud_texts() -> list:
    """主界面 HUD 的文本列表（含 灵气：/风水：/经:..纬:.. 等格子属性读数）。"""
    us = uis()
    if not us:
        return []
    return us[0].get("texts") or []


def read_anima():
    """读 HUD 当前选中格的「灵气」数值；读不到返回 None。"""
    ts = hud_texts()
    try:
        return int(ts[ts.index("灵气：") + 1])
    except Exception:
        return None


def read_point():
    """读 HUD 当前选中格坐标 "经:x 纬:y"，失败返回 None。"""
    for t in hud_texts():
        if t.startswith("经:") and "纬:" in t:
            try:
                xs, ys = t.split("经:")[1].split(" 纬:")[:2]
                return int(xs), int(ys)
            except Exception:
                return None
    return None


def find_button(text: str = "", path: str | None = None):
    """在活跃 UI 的按钮里找一个：text 子串匹配（可空）+ path 子串匹配（可空）。"""
    for u in uis():
        for e in u.get("elements") or []:
            if not (e.get("active") and e.get("interactable") and e.get("kind") == "button"):
                continue
            if text and text not in (e.get("text") or ""):
                continue
            if path and path not in (e.get("path") or ""):
                continue
            return {"uiType": u.get("type"), **e}
    return None


def find_button_by_path(path: str):
    """按 path 精确查找按钮（含空文本按钮），返回 (uiType, element)。"""
    for u in uis():
        for e in u.get("elements") or []:
            if e.get("active") and e.get("interactable") and e.get("kind") == "button" and (e.get("path") or "") == path:
                return u.get("type"), e
    return None, None


def dump(tag: str = ""):
    """打印一份结构化界面摘要，返回原始数据。"""
    s = state()
    d = (cmd("dialogue_state").get("data") or {})
    snap = snapshot()
    q = (cmd("probe_quests").get("data") or {})
    pl = s.get("player") or {}
    print(f"[{tag}] scene={s.get('scene')} inMap={s.get('inMap')} block={s.get('uiBlocking')} "
          f"battle={s.get('battleActive')} dlg={s.get('dialogueActive')} "
          f"hp={pl.get('hp')}/{pl.get('hpMax')} xy=({pl.get('x')},{pl.get('y')})")
    print(f"   dlg active={d.get('active')} text={str(d.get('uiText'))[:200]!r} opts={d.get('visibleTexts')}")
    for u in snap.get("uis") or []:
        els = [
            (e.get("text"), e.get("path"))
            for e in (u.get("elements") or [])
            if e.get("active") and e.get("interactable") and e.get("kind") == "button" and (e.get("text") or "")
        ]
        if els:
            print(f"   ui[{u.get('type')}] texts={(u.get('texts') or [])[:8]}")
            for e in els[:14]:
                print("      ", e)
    quests = q.get("quests") or []
    print("   quests:", [(x.get("confName"), x.get("curValue"), x.get("maxValue"), x.get("destX"), x.get("destY")) for x in quests])
    sc = cmd("scene_snapshot", {"radius": 6})
    if sc.get("ok"):
        d2 = sc.get("data") or {}
        print("   builds:", [(b.get("name"), b.get("x"), b.get("y"), b.get("dist")) for b in (d2.get("builds") or [])][:8])
        print("   units:", [(u.get("unitID"), u.get("x"), u.get("y")) for u in (d2.get("units") or [])][:12])
    return {"state": s, "dialogue": d, "ui": snap, "quests": quests}


def print_hud():
    """打印全部 UI 的文本（用于看格子属性、面板读数）。"""
    for i, u in enumerate(uis()):
        print(f"--- ui#{i} texts={json.dumps(u.get('texts') or [], ensure_ascii=False)}")
