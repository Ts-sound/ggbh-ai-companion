# -*- coding: utf-8 -*-
"""观测编译器：把 v31 桥接读口编译成小模型可读的语义快照。

view = 给 LLM 的紧凑视图（phase/player/grade/xiuwei/quest/uis/hint/alerts）
raw  = catalog 动作用的原始数据（state/ui_list/ui_snapshot/dialogue/battle/quests）
"""
from __future__ import annotations

from .catalog import ui_key

BLOCKING_UIS = ("UpGrade", "UpGradeAttr", "PropSelect", "GetReward", "FateFeatureTip",
                "DramaFortuitous", "BattleEnd", "Battle")


def _txtcap(texts, cap: int = 16, each: int = 40) -> list:
    out = []
    for t in texts or []:
        if t is None:
            continue
        s = str(t)[:each]
        if s and s not in out:
            out.append(s)
        if len(out) >= cap:
            break
    return out


def build_observe(bridge, pb: dict) -> dict:
    st = bridge.state() or {}
    dlg = (bridge.cmd("dialogue_state").get("data") or {})
    btl = (bridge.cmd("battle_diag").get("data") or {})
    uil = (bridge.cmd("ui_list").get("data") or {}).get("uis") or []
    snap = (bridge.cmd("ui_snapshot").get("data") or {}).get("uis") or []
    quests = (bridge.cmd("probe_quests").get("data") or {}).get("quests") or []
    attrs = (bridge.cmd("attrs", {"match": "grade"}).get("data") or {}).get("attrs") or []

    pl = st.get("player") or {}
    grade_id = None
    for a in attrs:
        if "grade" in str(a.get("field") or "").lower():
            grade_id = a.get("value")
            break
    grade_name = (pb.get("grades") or {}).get(str(grade_id), "")
    grade = f"{grade_name}({grade_id})" if grade_id is not None else None

    # 修为 a/b（HUD btnUpLev 文本）
    xiuwei = None
    for u in snap:
        for e in u.get("elements") or []:
            t = (e.get("text") or "").replace(" ", "")
            if t.startswith("修为：") or t.startswith("修为:"):
                try:
                    ab = t.replace("修为：", "").replace("修为:", "").split("/")
                    xiuwei = [int(ab[0]), int(ab[1])]
                except Exception:
                    pass
                if xiuwei:
                    break
        if xiuwei:
            break
    if not xiuwei:  # 再扫 ui_list 的 texts（有些界面把修为放纯文本里）
        for u in uil:
            if not u.get("active"):
                continue
            for t in u.get("texts") or []:
                ts = str(t).replace(" ", "")
                if ts.startswith("修为：") or ts.startswith("修为:"):
                    try:
                        ab = ts.replace("修为：", "").replace("修为:", "").split("/")
                        xiuwei = [int(ab[0]), int(ab[1])]
                        break
                    except Exception:
                        pass
            if xiuwei:
                break

    names = [(u.get("uiName") or u.get("type") or "") for u in uil if u.get("active")]
    if btl.get("isBattle") or st.get("scene") == "Battle":
        phase = "battle"
    elif dlg.get("active"):
        phase = "dialogue"
    elif any(ui_key(n).startswith(BLOCKING_UIS) for n in names):
        blocking = [ui_key(n) for n in names if ui_key(n).startswith(BLOCKING_UIS)]
        phase = "ui:" + "+".join(blocking[:2])
    elif st.get("uiBlocking"):
        phase = "ui_block"
    else:
        phase = "map"

    alerts = []
    for u in uil:
        if not u.get("active"):
            continue
        for t in u.get("texts") or []:
            if "本月时间不足" in str(t):
                alerts.append({"kind": "month_popup", "text": "本月时间不足→点「是」"})
                break
        if alerts:
            break
    if any(ui_key(n).startswith("BattleEnd") for n in names):
        alerts.append({"kind": "battle_end", "text": "战斗概况待确认"})
    if any("陷入瓶颈" in str(t) for u in uil if u.get("active") for t in (u.get("texts") or [])):
        alerts.append({"kind": "bottleneck", "text": "陷入瓶颈=修为已满：open_upgrade 读修为并按提示突破"})

    uis_view = []
    for u in uil:
        if not u.get("active"):
            continue
        n = u.get("uiName") or u.get("type") or "?"
        elements = []
        for e in u.get("elements") or []:
            if e.get("active") and e.get("interactable") and (e.get("text") or e.get("path")):
                label = str(e.get("text") or "")[:20] or (e.get("path") or "")[-24:]
                elements.append(f"[{e.get('kind')}]{label}")
        cap = 30 if (n or "").startswith(("UpGrade", "PropSelect")) else 16
        texts = _txtcap(u.get("texts"), cap)
        if n == "MapMain":
            # HUD 文本百余条：前 18 条 + 关键词过滤（境界/瓶颈/任务等），否则重要信息被截掉
            texts = _txtcap(u.get("texts"), 18)
            for t in u.get("texts") or []:
                if len(texts) >= 40:
                    break
                s = str(t)
                if any(k in s for k in ("修为", "瓶颈", "炼气", "筑基", "结晶", "金丹",
                                        "突破", "任务", "本月")) and s not in texts:
                    texts.append(s[:40])
        uis_view.append({"ui": n, "texts": texts, "elements": elements[:18]})

    q0 = quests[0] if quests else {}
    dx, dy = q0.get("destX"), q0.get("destY")
    dest = [dx, dy] if (isinstance(dx, int) and dx >= 0 and isinstance(dy, int) and dy >= 0) else None
    quest_view = {"title": q0.get("confName"), "desc": str(q0.get("desc") or "")[:200],
                  "cur": q0.get("curValue"), "max": q0.get("maxValue"), "dest": dest}

    hint = ""
    title = str(quest_view.get("title") or "")
    for k, v in (pb.get("quest_hints") or {}).items():
        if k and k in title:
            hint = str(v)
            break

    view = {
        "phase": phase,
        "scene": st.get("scene"),
        "player": {"x": pl.get("x"), "y": pl.get("y"), "hp": pl.get("hp"), "hpMax": pl.get("hpMax"),
                   "exp": pl.get("exp"), "dead": pl.get("dead")},
        "grade": grade,
        "xiuwei": xiuwei,
        "quest": quest_view,
        "hint": hint,
        "alerts": alerts,
        "uis": uis_view,
    }
    raw = {"state": st, "dialogue": dlg, "battle": btl, "ui_list": uil, "uis": snap, "quests": quests}
    return {"view": view, "raw": raw}
