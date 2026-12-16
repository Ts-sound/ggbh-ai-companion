# -*- coding: utf-8 -*-
"""agent 层测试：observe / catalog / protocol / runner / memory / 审计（假桥接，不碰真游戏与真实文件）。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from companion import catalog
from companion.agent import AgentConfig, AgentRunner
from companion.config import CompanionConfig
from companion.observe import build_observe
from companion.playbook import load_playbook
from companion.protocol import parse, system_prompt, user_prompt

PB = load_playbook()

STATE = {
    "inWorld": True, "inMap": True, "scene": "SceneMap",
    "map": {"width": 200, "height": 200, "areaId": 1},
    "player": {"x": 17, "y": 8, "hp": 320, "hpMax": 400, "exp": 260, "dead": False},
    "movement": {"active": False, "targetX": 0, "targetY": 0, "status": "idle", "error": ""},
    "uiBlocking": False, "battleActive": False,
}

XIUWEI_BTN = {"kind": "button", "active": True, "interactable": True,
              "text": "修为：1000/2346", "path": "Image/G:srInfo/G:btnUpLev"}


class FakeSync:
    def __init__(self):
        self.calls = []
        self.bag = []
        self.snap_uis = []
        self.list_uis = []
        self.is_battle = False

    def state(self):
        return dict(STATE)

    def cmd(self, type_, args=None, timeout=None):
        self.calls.append((type_, args))
        if type_ == "ui_snapshot":
            return {"ok": True, "data": {"uis": self.snap_uis}}
        if type_ == "ui_list":
            return {"ok": True, "data": {"uis": self.list_uis}}
        if type_ == "dialogue_state":
            return {"ok": True, "data": {"active": False, "visibleTexts": []}}
        if type_ == "battle_diag":
            return {"ok": True, "data": {"isBattle": self.is_battle}}
        if type_ == "probe_quests":
            return {"ok": True, "data": {"quests": [{"confName": "击杀树妖", "desc": "x",
                                                     "curValue": 0, "maxValue": 1,
                                                     "destX": 16, "destY": 12}]}}
        if type_ == "attrs":
            return {"ok": True, "data": {"attrs": []}}
        if type_ == "probe_bag":
            return {"ok": True, "data": {"allProps": self.bag}}
        if type_ == "find_item":
            return {"ok": True, "data": {"props": [{"propsID": 1011476, "name": "一品化晶丹"}]}}
        if type_ == "ui_get":
            return {"ok": True, "data": True}
        return {"ok": True, "status": "accepted", "data": {}}


def make_ctx(fb=None):
    fb = fb or FakeSync()
    ob = build_observe(fb, PB)
    return fb, catalog.Ctx(fb, ob, PB), ob


def _iso(monkeypatch, tmp_path):
    """隔离真实 agent_runs/ 与 memory.json，防止测试污染仓库文件。"""
    from companion import agent as agent_mod
    from companion import memory as memory_mod
    monkeypatch.setattr(agent_mod, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(memory_mod, "MEMORY_PATH", tmp_path / "memory.json")


def _mk_runner(fb, reply, **kw):
    cfg = CompanionConfig()
    cfg.llm.base_url = "http://x"
    cfg.llm.model = "m"
    return AgentRunner(cfg, bridge=fb, llm_chat=lambda m: reply, pb=PB,
                       agent_cfg=AgentConfig(step_gap_sec=0), **kw)


def test_playbook_loads():
    assert PB["version"] == 3
    assert "突破筑基境" in PB["quest_hints"]
    assert PB["grades"]["9"] == "结晶初期"
    assert PB["pitfalls"] and PB["rules"]
    # 场景手册：每个场景能做什么
    scenes = dict(PB["scenes"])
    assert "map" in scenes and "ui:UpGrade" in scenes and "bottleneck(修为已满)" in scenes
    # 知识库不写死材料/丹药 ID：以游戏实际提示 + 记忆模块为准
    assert "5031726" not in json.dumps(PB, ensure_ascii=False)
    assert "1011476" not in json.dumps(PB, ensure_ascii=False)


def test_observe_view_and_xiuwei():
    fb = FakeSync()
    fb.snap_uis = [{"type": "UIMapMain", "active": True, "texts": [],
                    "elements": [{"kind": "button", "active": True, "interactable": True,
                                  "text": "修为：2346/5976",
                                  "path": "Image/G:srInfo/G:btnUpLev"}]}]
    ob = build_observe(fb, PB)
    assert ob["view"]["xiuwei"] == [2346, 5976]
    assert ob["view"]["phase"] == "map"
    assert ob["view"]["quest"]["title"] == "击杀树妖"
    assert ob["view"]["quest"]["dest"] == [16, 12]
    assert "complete_stuck_quest" in ob["view"]["hint"]


def test_observe_texts_xiuwei_and_bottleneck():
    fb = FakeSync()
    fb.list_uis = [{"uiName": "UIMapMain", "active": True,
                    "texts": ["陷入瓶颈", "炼气中期", "修为：2346/2346"], "elements": []}]
    ob = build_observe(fb, PB)
    assert ob["view"]["xiuwei"] == [2346, 2346]  # texts 里也能读修为
    assert any(a["kind"] == "bottleneck" for a in ob["view"]["alerts"])


def test_affordances_and_add_exp_execute():
    fb = FakeSync()
    fb.snap_uis = [{"type": "UIMapMain", "active": True, "texts": [],
                    "elements": [dict(XIUWEI_BTN)]}]
    ob = build_observe(fb, PB)
    ctx = catalog.Ctx(fb, ob, PB)
    affs = catalog.affordances(ctx)
    names = [a["action"] for a in affs]
    assert "add_exp" in names and "complete_stuck_quest" in names and "go" in names
    add = next(a for a in affs if a["action"] == "add_exp")
    assert add["args"]["exp"] == 2000  # 差 1346 → 向上取整 2000
    res = catalog.execute(ctx, "add_exp", {"n": 2})
    assert res.ok is True
    invokes = [c for c in fb.calls if c[0] == "invoke"]
    assert len(invokes) == 2
    assert all(c[1]["method"] == "AddExp" and c[1]["args"] == [1000] for c in invokes)
    # 模型直觉：传总量也接受（1000 倍数 → 次数；非 1000 倍数拒绝）
    assert catalog.execute(ctx, "add_exp", {"exp": 3000}).ok is True
    assert len([c for c in fb.calls if c[0] == "invoke"]) == 5
    assert catalog.execute(ctx, "add_exp", {"n": 1000}).ok is True      # n=1000 → 1 次
    assert catalog.execute(ctx, "add_exp", {"n": 500}).code == catalog.E_INVALID_ARG
    assert catalog.execute(ctx, "add_exp", {"n": 0}).code == catalog.E_INVALID_ARG


def test_add_exp_not_offered_when_xiuwei_unknown():
    fb, ctx, _ = make_ctx()  # 无修为元素 → 观测不到
    names = [a["action"] for a in catalog.affordances(ctx)]
    assert "add_exp" not in names  # 先 open_upgrade 读修为，不许盲加


def test_add_exp_not_offered_when_full():
    fb = FakeSync()
    fb.snap_uis = [{"type": "UIMapMain", "active": True, "texts": [],
                    "elements": [{"kind": "button", "active": True, "interactable": True,
                                  "text": "修为：5976/5976", "path": "x/G:btnUpLev"}]}]
    ob = build_observe(fb, PB)
    ctx = catalog.Ctx(fb, ob, PB)
    names = [a["action"] for a in catalog.affordances(ctx)]
    assert "add_exp" not in names


def test_use_pill_adds_when_missing():
    fb, ctx, _ = make_ctx()
    res = catalog.execute(ctx, "use_pill", {"propsID": 1011855})
    assert res.ok is True
    types = [c[0] for c in fb.calls]
    assert "add_item" in types and "use_item" in types


def test_submit_quest_item_flow():
    fb = FakeSync()
    fb.bag = [{"propsID": 5041015, "soleID": "K1", "name": "树妖魂珠", "count": 1}]
    fb.list_uis = [{"uiName": "UIPropSelect", "type": "UIPropSelect", "active": True, "texts": []}]
    fb.snap_uis = [{"type": "UIPropSelect", "active": True, "texts": [], "elements": []}]
    ob = build_observe(fb, PB)
    ctx = catalog.Ctx(fb, ob, PB)
    affs = catalog.affordances(ctx)
    assert any(a["action"] == "submit_quest_item" for a in affs)
    res = catalog.execute(ctx, "submit_quest_item", {})
    assert res.ok is True
    adds = [c for c in fb.calls if c[0] == "ui_invoke" and c[1].get("method") == "AddSelectProps"]
    assert len(adds) == 1
    ref = adds[0][1]["args"][0]
    assert 'GetProps("K1")' in ref["__ref"]["path"]
    methods = [c[1].get("method") for c in fb.calls if c[0] == "ui_invoke"]
    assert "UpdateUI" in methods and "OnOKClick" in methods


def test_bad_args_rejected():
    fb, ctx, _ = make_ctx()
    assert catalog.execute(ctx, "add_exp", {"n": 0}).code == catalog.E_INVALID_ARG
    assert catalog.execute(ctx, "bogus_action", {}).code == catalog.E_INVALID_ARG
    assert catalog.execute(ctx, "use_pill", {"propsID": "x"}).code == catalog.E_INVALID_ARG
    assert catalog.execute(ctx, "add_materials", {"ids": []}).code == catalog.E_INVALID_ARG


AFFS = [{"action": "add_exp", "args": {"n": 2}, "why": "修为未满"},
        {"action": "go", "args": {"x": 16, "y": 12}, "why": "任务目的地"}]


def test_protocol_parse_variants():
    r = parse('{"action":"add_exp","args":{"n":2},"reason":"补修为"}', AFFS)
    assert r["action"] == "add_exp" and r["args"]["n"] == 2
    r2 = parse('```json\n{"action":"go","args":{"x":1,"y":2},"reason":"r"}\n```', AFFS)
    assert r2["action"] == "go"
    r3 = parse("我觉得应该先 add_exp 补修为", AFFS)
    assert r3["action"] == "add_exp"
    assert parse("完全看不懂", AFFS) is None
    assert parse("2", AFFS, menu_mode=True)["action"] == "go"


def test_prompts_contain_scenes_and_state():
    view = {"phase": "map", "quest": {"title": "击杀树妖"}}
    sysp = system_prompt("推进主线", "提示文本", ["坑1"], [["map", "可自由行动"], ["battle", "撑倒计时"]])
    assert "只输出一行 JSON" in sysp and "坑1" in sysp and "推进主线" in sysp
    assert "场景手册" in sysp and "撑倒计时" in sysp
    usr = user_prompt(view, AFFS, [{"action": "x", "ok": True, "code": "", "msg": ""}])
    assert "可用动作" in usr and "击杀树妖" in usr


def test_agent_step_executes_llm_choice(tmp_path, monkeypatch):
    _iso(monkeypatch, tmp_path)
    fb = FakeSync()
    fb.snap_uis = [{"type": "UIMapMain", "active": True, "texts": [],
                    "elements": [dict(XIUWEI_BTN)]}]
    runner = _mk_runner(fb, '{"action":"add_exp","args":{"exp":1000},"reason":"补修为"}')
    out = runner.step("推进主线")
    assert out["result"]["ok"] is True
    assert any(c[0] == "invoke" for c in fb.calls)
    assert runner.history[-1]["ok"] is True


def test_agent_rejects_offlist_action(tmp_path, monkeypatch):
    _iso(monkeypatch, tmp_path)
    fb = FakeSync()
    fb.is_battle = True  # 战斗中 add_exp 不可用
    runner = _mk_runner(fb, '{"action":"add_exp","args":{"exp":1000},"reason":"x"}')
    out = runner.step("g")
    assert out["result"]["ok"] is False
    assert out["result"]["code"] == "E_INVALID_ARG"
    assert not any(c[0] == "invoke" for c in fb.calls)


def test_agent_finish_stops_loop(tmp_path, monkeypatch):
    _iso(monkeypatch, tmp_path)
    runner = _mk_runner(FakeSync(), '{"action":"finish","args":{},"reason":"完成"}')
    summary = runner.run("g", max_steps=5)
    assert summary["stopped"] == "finish" and summary["steps"] == 1


def test_loop_guard_stops_repeated_action(tmp_path, monkeypatch):
    """同 (action,args) 连做 4 次即停（防 30 连加修为事故重演）。"""
    _iso(monkeypatch, tmp_path)
    fb = FakeSync()
    fb.snap_uis = [{"type": "UIMapMain", "active": True, "texts": [],
                    "elements": [dict(XIUWEI_BTN)]}]
    runner = _mk_runner(fb, '{"action":"add_exp","args":{"exp":1000},"reason":"补"}')
    summary = runner.run("g", max_steps=10)
    assert summary["stopped"] == "loop" and summary["steps"] == 4
    lines = (tmp_path / runner._audit_file.name).read_text(encoding="utf-8").strip().splitlines()
    assert json.loads(lines[0])["type"] == "run"  # 运行头部（goal/model/bridge）
    assert json.loads(lines[-1])["type"] == "step"


def test_audit_records_read_and_output(tmp_path, monkeypatch):
    """事后检查：审计必须记录模型读了哪些数据、原样输出了什么。"""
    _iso(monkeypatch, tmp_path)
    fb = FakeSync()
    fb.snap_uis = [{"type": "UIMapMain", "active": True, "texts": [],
                    "elements": [dict(XIUWEI_BTN)]}]
    runner = _mk_runner(fb, '{"action":"add_exp","args":{"exp":1000},"reason":"补修为"}')
    out = runner.step("g")
    assert out["result"]["ok"] is True
    files = list(tmp_path.glob("run_*.jsonl"))
    assert len(files) == 1
    rec = json.loads(files[0].read_text(encoding="utf-8").strip().splitlines()[-1])
    assert rec["type"] == "step"
    assert rec["read"]["view"]["quest"]["title"] == "击杀树妖"          # 读了什么
    assert any(a["action"] == "add_exp" for a in rec["read"]["affordances"])
    assert "补修为" in rec["llm_raw"]                                     # 原样输出
    assert rec["choice"]["action"] == "add_exp"
    assert rec["latency_ms"] >= 0


def test_memory_roundtrip(tmp_path, monkeypatch):
    from companion import memory
    monkeypatch.setattr(memory, "MEMORY_PATH", tmp_path / "memory.json")
    memory.remember("筑基·集气丸", "1011855")
    memory.remember("筑基·集气丸", "1011855（用后到炼气后期）")
    hits = memory.recall("集气丸")
    assert len(hits) == 1 and "1011855" in hits[0]
    memory.append_log("测试会话")
    d = memory.digest()
    assert d["memo"]["筑基·集气丸"] and d["recent"]
    data = json.loads((tmp_path / "memory.json").read_text(encoding="utf-8"))
    assert data["entries"]["筑基·集气丸"]["count"] == 2  # 同 key 覆盖更新而非重复


def test_remember_action_feeds_lookup(tmp_path, monkeypatch):
    from companion import memory
    monkeypatch.setattr(memory, "MEMORY_PATH", tmp_path / "memory.json")
    fb, ctx, _ = make_ctx()
    res = catalog.execute(ctx, "remember", {"key": "筑基·材料", "value": "见突破界面文本"})
    assert res.ok is True
    res2 = catalog.execute(ctx, "lookup", {"q": "筑基"})
    assert res2.ok is True
    assert any("筑基·材料" in h for h in res2.data["hits"])
    assert catalog.execute(ctx, "remember", {"key": "", "value": "x"}).code == catalog.E_INVALID_ARG


def test_agent_observe_injects_memory(tmp_path, monkeypatch):
    from companion import memory
    monkeypatch.setattr(memory, "MEMORY_PATH", tmp_path / "memory.json")
    memory.remember("结晶·材料", "待探索")
    runner = _mk_runner(FakeSync(), "")
    ob = runner.observe()
    assert ob["view"]["memory"]["memo"]["结晶·材料"] == "待探索"
