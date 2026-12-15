#!/usr/bin/env python
"""战斗续打:点「开始战斗」->每回合读状态->battle_skill 左右槽轮换->战斗结束回地图后读任务进度。
低血量(<100)停手汇报,不硬打。"""
from __future__ import annotations

import sys
import time

import play_main_quest as p


def main():
    obs = p.observe("pre_start")
    el = p.find_button(obs, ("开始战斗",))
    print("EL", el)
    if el:
        p.click(el)
    time.sleep(2)
    for i in range(30):
        dg = p.cmd("battle_diag").get("data") or {}
        st = p.state()
        pl = st.get("player") or {}
        print(f"round{i} scene={st.get('scene')} battle={st.get('battleActive')} hp={pl.get('hp')}/{pl.get('hpMax')} diagBattle={dg.get('isBattle')} inputCtrlNull={dg.get('inputCtrlNull')}")
        if st.get("scene") != "Battle" and not dg.get("isBattle"):
            break
        if dg.get("inputCtrlNull") is False:
            t = 1 if i % 2 == 0 else 2
            r = p.cmd("battle_skill", {"type": t})
            print(f" skill{t} ok={r.get('ok')} err={r.get('error')}")
        time.sleep(2.5)
        hp = (p.state().get("player") or {}).get("hp") or 999
        if hp < 100:
            print("HP LOW:", hp)
            break
    obs = p.observe("battle_end_state")
    print("quests:", p.cmd("probe_quests").get("data"))
    print("state:", p.state())
    p.shot("battle_end")
    return 0


if __name__ == "__main__":
    sys.exit(main())
