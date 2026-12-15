#!/usr/bin/env python
"""第二轮实测(v13):回血丹验证(set_hp+六品化瘀丹+背包差分)、give_item、enter_build、battle_start/skill/exit。前提:已进地图。"""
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
OUT_DIR = Path(__file__).resolve().parent.parent / "debug_shots"
results: dict = {}


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def cmd(ctype, args=None):
    body = {"id": f"probe2-{int(time.time()*1000)}", "type": ctype, "args": args or {}}
    r = httpx.post(f"{BRIDGE}/command", json=body, timeout=10)
    out = r.json()
    log(f"{ctype} {args or {}} -> ok={out.get('ok')} status={out.get('status')} err={out.get('error')} data={json.dumps(out.get('data'), ensure_ascii=False)[:300]}")
    return out


def state():
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def bag():
    return (cmd("probe_bag").get("data") or {}).get("allProps") or []


def count_of(items, pid):
    return sum(i["count"] for i in items if i["propsID"] == pid)


def shot(name):
    p = OUT_DIR / f"probe2_{name}.png"
    pyautogui.screenshot(str(p))
    log(f"截图 {p}")


def main():
    st = state()
    log(f"start player={st.get('player')}")
    results["start"] = st

    # 1) 回血丹:设血 100 -> 用六品化瘀丹(1011051) -> 查 hp 与数量
    before = bag()
    cmd("set_hp", {"hp": 100})
    time.sleep(0.3)
    log(f"set_hp 后 state hp={(state().get('player') or {}).get('hp')}")
    r = cmd("use_item", {"propsID": 1011051})
    results["use_heal_pill"] = r
    time.sleep(1.2)
    after = bag()
    hp_after = (state().get("player") or {}).get("hp")
    results["heal_pill"] = {"hp_after": hp_after, "count_before": count_of(before, 1011051), "count_after": count_of(after, 1011051)}
    log(f"化瘀丹结果: {results['heal_pill']}")
    shot("after_heal")

    # 2) give_item:送宗门推荐信(6071014)给最近 NPC
    units = (cmd("probe_units", {"range": 6}).get("data") or {}).get("units") or []
    npc = next((u for u in units if not u.get("isPlayer") and not u.get("isDie")), None)
    if npc:
        log(f"give 目标 NPC {npc}")
        n0 = count_of(bag(), 6071014)
        r = cmd("give_item", {"unitID": npc["unitID"], "propsID": 6071014, "count": 1})
        results["give_item"] = r
        time.sleep(1)
        n1 = count_of(bag(), 6071014)
        results["give_counts"] = {"before": n0, "after": n1}
        log(f"推荐信数量 {n0} -> {n1}")
        shot("after_give")
        cmd("dialogue_close")  # 若弹出对话先关掉
        time.sleep(0.5)
    else:
        results["give_item"] = "skipped_no_npc"

    # 3) enter_build:先走到愚村(19,9)建筑格附近再 OpenBuild
    pl = state().get("player") or {}
    log(f"当前在 ({pl.get('x')},{pl.get('y')}),移动去愚村 (19,9)")
    cmd("move_to", {"x": 19, "y": 9})
    for _ in range(20):
        time.sleep(1)
        s = state()
        if (s.get("movement") or {}).get("status") in ("arrived", "failed"):
            break
    log(f"移动后 player={state().get('player')} movement={(state().get('movement'))}")
    r = cmd("enter_build", {"x": 19, "y": 9})
    results["enter_build"] = r
    time.sleep(2)
    shot("after_enter_build")
    # 尝试关掉建筑 UI
    cmd("close_all_ui")
    time.sleep(1)
    shot("after_close_all_ui")

    # 4) 战斗:先无敌 -> 对最近 NPC 开战 -> 放技能 -> 退出
    cmd("god")
    units = (cmd("probe_units", {"range": 6}).get("data") or {}).get("units") or []
    npc = next((u for u in units if not u.get("isPlayer") and not u.get("isDie")), None)
    if npc:
        log(f"战斗目标 NPC {npc}")
        r = cmd("battle_start", {"unitID": npc["unitID"]})
        results["battle_start"] = r
        for i in range(15):
            time.sleep(1)
            s = state()
            log(f"  battleActive={s.get('battleActive')} inMap={s.get('inMap')} player={s.get('player')}")
            if s.get("battleActive"):
                break
        shot("in_battle")
        for slot, nm in [(1, "SkillLeft"), (2, "SkillRight"), (4, "Ability")]:
            r = cmd("battle_skill", {"type": slot})
            results[f"battle_skill_{nm}"] = r
            time.sleep(1.5)
            shot(f"battle_skill_{nm}")
        r = cmd("battle_exit")
        results["battle_exit"] = r
        time.sleep(3)
        log(f"退出后 state={state()}")
        shot("after_battle_exit")
    else:
        results["battle_start"] = "skipped_no_npc"

    out = OUT_DIR / "probe2_latest.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"结果存 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
