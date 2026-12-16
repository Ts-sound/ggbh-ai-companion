# -*- coding: utf-8 -*-
"""双协议：JSON（默认）/编号菜单（降级）。把小模型输出解析成动作选择。"""
from __future__ import annotations

import json
import re


def system_prompt(goal: str, hint: str, pitfalls: list, scenes: list = None) -> str:
    pit = "\n".join(f"- {p}" for p in (pitfalls or [])[:6])
    h = f"\n【任务知识】{hint}\n" if hint else ""
    sc = "\n".join(f"- {k}：{v}" for k, v in (scenes or []))
    return (
        "你在操控《鬼谷八荒》，每一步只做一个动作。\n"
        f"当前目标：{goal}\n"
        "输出规则（严格遵守）：\n"
        '1. 只输出一行 JSON：{"action":"动作名","args":{...},"reason":"一句话理由"}，禁止输出其它任何文字。\n'
        "2. action 必须从【可用动作】里选；args 优先照抄该动作预填的参数，不要编造参数或坐标。\n"
        '3. 目标已达成或没有可用动作时，输出 {"action":"finish","args":{},"reason":"原因"}。\n'
        "4. 游戏状态里的【记忆】是你之前记的备忘录/日记；发现新材料ID、丹药品级、气运选择时用 remember 记录（key 简短、value 明确），已有记忆直接复用，不要重复探索。\n"
        f"5. 【场景手册】（view.phase 是你当前所在场景；每个场景能做什么见下）\n{sc}\n"
        f"{h}【经验教训】\n{pit}\n"
    )


def user_prompt(view: dict, affordances: list, history: list) -> str:
    hx = ""
    if history:
        lines = []
        for i, h in enumerate(history[-8:], 1):
            state = "ok" if h.get("ok") else f"FAIL {h.get('code')} {str(h.get('msg'))[:60]}"
            lines.append(f"{i}. {h.get('action')} -> {state}")
        hx = "\n【最近动作结果】\n" + "\n".join(lines)
    return (
        "【游戏状态】\n" + json.dumps(view, ensure_ascii=False, separators=(",", ":"))
        + "\n【可用动作】\n" + json.dumps(affordances, ensure_ascii=False, separators=(",", ":"))
        + hx
        + "\n只输出一行 JSON。"
    )


def render_menu(view: dict, affordances: list) -> str:
    q = (view.get("quest") or {}).get("title")
    lines = [f"状态：{view.get('phase')} 境界:{view.get('grade')} 修为:{view.get('xiuwei')} 任务:{q}"]
    for i, a in enumerate(affordances, 1):
        args = json.dumps(a.get("args") or {}, ensure_ascii=False)
        lines.append(f"{i}. {a.get('action')} args={args} {a.get('why')}")
    lines.append("只回复编号。")
    return "\n".join(lines)


def _extract_json(text: str):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.MULTILINE).strip()
    try:
        obj = json.loads(t)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    i = t.find("{")
    if i >= 0:
        try:
            obj, _ = json.JSONDecoder().raw_decode(t[i:])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def parse(text: str, affordances: list, menu_mode: bool = False):
    """返回 {action,args,reason}；解析失败返回 None。"""
    if menu_mode:
        m = re.match(r"^\s*(\d+)\s*$", (text or "").strip())
        if m:
            idx = int(m.group(1)) - 1
            if 0 <= idx < len(affordances):
                a = affordances[idx]
                return {"action": a.get("action"), "args": dict(a.get("args") or {}),
                        "reason": a.get("why", "")}
        return None
    obj = _extract_json(text)
    if isinstance(obj, dict) and obj.get("action"):
        args = obj.get("args")
        return {"action": str(obj.get("action")), "args": args if isinstance(args, dict) else {},
                "reason": str(obj.get("reason") or "")[:120]}
    t = text or ""
    for a in affordances:
        n = str(a.get("action") or "")
        if n and (f'"{n}"' in t or re.search(rf"\b{re.escape(n)}\b", t)):
            return {"action": n, "args": dict(a.get("args") or {}), "reason": "fallback文本匹配"}
    return None
