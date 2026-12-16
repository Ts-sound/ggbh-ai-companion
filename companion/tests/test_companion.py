import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from companion.app import create_app
from companion.bridge import BridgePoller
from companion.config import CompanionConfig
from companion.llm import LLMResult
from companion.session import Session

STATE = {
    "inWorld": True, "inMap": True, "scene": "SceneMap",
    "map": {"width": 128, "height": 128, "areaId": 103},
    "player": {"x": 54, "y": 61, "hp": 320, "hpMax": 400},
    "movement": {"active": False, "targetX": 0, "targetY": 0, "status": "idle", "error": ""},
    "uiBlocking": False, "battleActive": False,
}


class FakeBridge:
    def __init__(self):
        self.commands = []
        self.fail = False

    async def get_state(self, since):
        if self.fail:
            raise RuntimeError("down")
        return {"ok": True, "seq": 0, "state": STATE, "events": []}

    async def send_command(self, command_id, type_, args=None):
        self.commands.append((command_id, type_, args))
        return {"ok": True, "id": command_id, "status": "accepted"}


class FakeLLM:
    configured = True

    def __init__(self, result=None, error=None):
        self.result = result or LLMResult(text="好的")
        self.error = error
        self.calls = 0

    async def chat(self, messages):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result


def make_client(llm=None, bridge=None, state=None):
    cfg = CompanionConfig()
    cfg.proactive.enabled = False
    app = create_app(cfg, bridge=bridge or FakeBridge(), llm=llm or FakeLLM(), start_poller=False)
    if state is not None:
        app.state.service.state = state
    return app, TestClient(app)


def test_chat_creates_suggestion_and_confirm_executes():
    llm = FakeLLM(LLMResult(text="我看看地图", tool_calls=[{"name": "propose_move_to", "args": {"x": 60, "y": 61, "reason": "去前面看看"}}]))
    bridge = FakeBridge()
    app, client = make_client(llm, bridge, state=dict(STATE))
    with client:
        r = client.post("/api/chat", json={"text": "带我去前面"})
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        sugg = body["suggestion"]
        assert sugg["type"] == "move_to" and sugg["status"] == "pending"
        # 未确认前绝不执行
        assert bridge.commands == []

        r2 = client.post(f"/api/suggestions/{sugg['id']}/confirm")
        assert r2.json()["ok"] is True
        assert r2.json()["suggestion"]["status"] == "confirmed"
        assert len(bridge.commands) == 1 and bridge.commands[0][1] == "move_to"

        # 到达事件 -> executed（直接喂给 session 模拟轮询事件处理）
        svc = app.state.service
        svc.session.handle_bridge_event({"type": "arrived", "data": {"x": 60, "y": 61}})
        assert svc.session.suggestions[sugg["id"]].status == "executed"


def test_reject_suggestion_does_not_execute():
    llm = FakeLLM(LLMResult(text="", tool_calls=[{"name": "propose_move_to", "args": {"x": 10, "y": 10, "reason": "过去"}}]))
    bridge = FakeBridge()
    _, client = make_client(llm, bridge, state=dict(STATE))
    with client:
        sugg = client.post("/api/chat", json={"text": "过去"}).json()["suggestion"]
        r = client.post(f"/api/suggestions/{sugg['id']}/reject")
        assert r.json()["suggestion"]["status"] == "rejected"
        assert bridge.commands == []


def test_new_suggestion_expires_old_and_confirm_is_idempotent():
    llm = FakeLLM(LLMResult(text="", tool_calls=[{"name": "propose_move_to", "args": {"x": 10, "y": 10, "reason": "a"}}]))
    bridge = FakeBridge()
    app, client = make_client(llm, bridge, state=dict(STATE))
    with client:
        s1 = client.post("/api/chat", json={"text": "one"}).json()["suggestion"]
        s2 = client.post("/api/chat", json={"text": "two"}).json()["suggestion"]
        svc = app.state.service
        assert svc.session.suggestions[s1["id"]].status == "expired"
        client.post(f"/api/suggestions/{s2['id']}/confirm")
        client.post(f"/api/suggestions/{s2['id']}/confirm")
        assert len(bridge.commands) == 1  # 重复确认只发一次命令


def test_expired_and_stale_suggestions():
    sess = Session(suggestion_ttl_sec=10)
    async def run():
        s = sess.create_suggestion("move_to", {"x": 1, "y": 2}, "r", STATE)
        s.created_at = time.time() - 100
        assert sess.get_suggestion(s.id, STATE).status == "expired"
        s2 = sess.create_suggestion("move_to", {"x": 1, "y": 2}, "r", STATE)
        changed = dict(STATE); changed["scene"] = "Other"
        assert sess.get_suggestion(s2.id, changed).status == "stale"
    asyncio.run(run())


def test_invalid_tool_args_discarded():
    llm = FakeLLM(LLMResult(text="好的", tool_calls=[{"name": "propose_move_to", "args": {"x": "bad", "y": 1, "reason": "r"}}]))
    _, client = make_client(llm, FakeBridge(), state=dict(STATE))
    with client:
        body = client.post("/api/chat", json={"text": "走"}).json()
        assert body["suggestion"] is None


def test_out_of_range_tool_args_discarded():
    llm = FakeLLM(LLMResult(text="", tool_calls=[{"name": "propose_move_to", "args": {"x": 9999, "y": 1, "reason": "r"}}]))
    _, client = make_client(llm, FakeBridge(), state=dict(STATE))
    with client:
        assert client.post("/api/chat", json={"text": "走"}).json()["suggestion"] is None


def test_llm_failure_returns_error_but_service_alive():
    llm = FakeLLM(error=RuntimeError("timeout"))
    _, client = make_client(llm, FakeBridge(), state=dict(STATE))
    with client:
        body = client.post("/api/chat", json={"text": "在吗"}).json()
        assert body["ok"] is False and "timeout" in body["error"]
        assert client.get("/api/status").status_code == 200


def test_empty_and_long_messages_rejected():
    _, client = make_client()
    with client:
        assert client.post("/api/chat", json={"text": "  "}).status_code == 400
        assert client.post("/api/chat", json={"text": "x" * 4001}).status_code == 400


def test_status_does_not_leak_api_key():
    cfg = CompanionConfig()
    cfg.llm.api_key = "SECRET-KEY"
    cfg.llm.base_url = "https://example.com/v1"
    cfg.llm.model = "m"
    cfg.proactive.enabled = False
    app = create_app(cfg, bridge=FakeBridge(), llm=FakeLLM(), start_poller=False)
    with TestClient(app) as client:
        text = client.get("/api/status").text
        assert "SECRET-KEY" not in text


class ScriptedBridge:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def get_state(self, since):
        self.calls.append(since)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def test_poller_seq_reset_and_disconnect():
    bridge = ScriptedBridge([
        {"ok": True, "seq": 5, "state": STATE, "events": [{"seq": 5, "type": "arrived", "data": {}}]},
        RuntimeError("down"),
        {"ok": True, "seq": 1, "state": STATE, "events": []},   # seq 回退 -> 重拉 since=0
        {"ok": True, "seq": 1, "state": STATE, "events": []},
    ])
    seen_events = []
    async def on_events(evs): seen_events.extend(evs)
    async def on_state(st): pass
    async def on_conn(ok): pass
    poller = BridgePoller(bridge, on_state=on_state, on_events=on_events, on_connection=on_conn)

    async def run():
        assert await poller.poll_once() is True and poller.seq == 5
        assert await poller.poll_once() is False and poller.connected is False
        assert await poller.poll_once() is True and poller.seq == 1
    asyncio.run(run())
    assert seen_events and seen_events[0]["type"] == "arrived"
    assert 0 in bridge.calls  # 重置后以 since=0 重拉


def test_messages_single_leading_system():
    # Ollama/Jinja 模板要求 system 只能在开头出现一次
    from companion.app import CompanionService
    svc = CompanionService(CompanionConfig(), bridge=FakeBridge(), llm=FakeLLM(), start_poller=False)
    svc.state = dict(STATE)
    msgs = svc._build_messages(extra_system="主动事件提示")
    assert msgs[0]["role"] == "system"
    assert sum(1 for m in msgs if m["role"] == "system") == 1
    assert "当前游戏状态" in msgs[0]["content"] and "主动事件提示" in msgs[0]["content"]


def test_mock_mod_contract():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).parent))
    from mock_mod import MockMod

    mod = MockMod(delay=60)
    st = mod.state(0)
    assert st["state"]["inMap"] is True and st["state"]["player"]["x"] == 54
    code, resp = mod.command({"id": "c1", "type": "move_to", "args": {"x": 999, "y": 0}})
    assert resp["error"] == "out_of_range"
    code, resp = mod.command({"id": "c2", "type": "move_to", "args": {"x": 55, "y": 61}})
    assert resp["ok"] is True
    code, resp = mod.command({"id": "c3", "type": "bogus", "args": {}})
    assert resp["ok"] is False


def test_proactive_cooldown(monkeypatch):
    cfg = CompanionConfig()
    cfg.proactive.enabled = True
    cfg.proactive.min_interval_sec = 1000
    cfg.proactive.per_type_cooldown_sec = 1000
    llm = FakeLLM(LLMResult(text="注意血量"))
    app = create_app(cfg, bridge=FakeBridge(), llm=llm, start_poller=False)
    svc = app.state.service
    asyncio.run(svc.maybe_proactive([{"type": "hp_low", "data": {}}]))
    asyncio.run(svc.maybe_proactive([{"type": "hp_low", "data": {}}]))
    assert llm.calls == 1  # 第二次被全局间隔节流


def test_dashboard_endpoint(monkeypatch, tmp_path):
    from companion import agent as agent_mod
    from companion import memory as memory_mod
    monkeypatch.setattr(agent_mod, "AUDIT_DIR", tmp_path)
    monkeypatch.setattr(memory_mod, "MEMORY_PATH", tmp_path / "memory.json")
    _, client = make_client()
    with client:
        r = client.get("/api/dashboard")
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True and body["connected"] is False
        assert "quests" in body and "bag" in body and "uis" in body
        assert body["phase"] in ("map", "ui_block", "battle")
        assert body["agent"] is None and body["memory"] == {}
