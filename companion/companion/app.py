from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import agent as agent_mod
from . import memory as memory_mod
from .bridge import BridgeClient, BridgePoller
from .catalog import ui_key
from .config import CompanionConfig, load_config
from .llm import LLMClient
from .observe import BLOCKING_UIS
from .playbook import load_playbook
from .session import Session

log = logging.getLogger(__name__)

PROACTIVE_TYPES = {"hp_low", "hp_recovered", "battle_started", "battle_ended", "scene_changed"}


def agent_tail(max_steps_shown: int = 12):
    """读最新一次 agent 运行的审计尾部（事后检查：每步读了什么/输出了什么/结果）。"""
    try:
        files = sorted(agent_mod.AUDIT_DIR.glob("run_*.jsonl"), key=lambda p: p.stat().st_mtime)
        if not files:
            return None
        f = files[-1]
        lines = f.read_text(encoding="utf-8").strip().splitlines()[-40:]
        goal, steps = None, []
        for ln in lines:
            try:
                rec = json.loads(ln)
            except Exception:
                continue
            if rec.get("type") == "run":
                goal = rec.get("goal")
            elif rec.get("type") == "step":
                r = rec.get("result") or {}
                steps.append({"t": rec.get("t"), "phase": rec.get("phase"),
                              "action": r.get("action"), "ok": r.get("ok"), "code": r.get("code"),
                              "msg": str(r.get("msg") or "")[:60],
                              "latency_ms": rec.get("latency_ms"),
                              "reason": str(r.get("reason") or "")[:80]})
        return {"goal": goal, "steps": steps[-max_steps_shown:], "file": f.name}
    except Exception:
        return None


def validate_tool_call(name: Any, args: Any, state: dict[str, Any]) -> tuple[str, dict[str, Any], str] | None:
    """校验模型工具调用；返回 (type, args, reason)，非法返回 None。"""
    if not isinstance(name, str) or not isinstance(args, dict):
        return None
    reason = str(args.get("reason") or "")[:200]
    if name == "propose_stop":
        return "stop", {}, reason or "建议停下来"
    if name == "propose_move_to":
        x, y = args.get("x"), args.get("y")
        # 必须是整数（bool 是 int 子类，需排除）
        if isinstance(x, bool) or isinstance(y, bool):
            return None
        if not isinstance(x, int) or not isinstance(y, int):
            return None
        m = state.get("map") if isinstance(state.get("map"), dict) else None
        if m:
            w, h = m.get("width"), m.get("height")
            if isinstance(w, int) and isinstance(h, int):
                if not (0 <= x < w and 0 <= y < h):
                    return None
        else:
            if x < 0 or y < 0:
                return None
        return "move_to", {"x": x, "y": y}, reason or f"建议走到 ({x}, {y})"
    return None


class CompanionService:
    def __init__(self, cfg: CompanionConfig, bridge: Any = None, llm: Any = None, start_poller: bool = True):
        self.cfg = cfg
        self.session = Session()
        self.bridge = bridge if bridge is not None else BridgeClient(cfg.bridge_url)
        self.llm = llm if llm is not None else LLMClient(cfg.llm)
        self.state: dict[str, Any] = {}
        self.poller = BridgePoller(
            self.bridge,
            interval=0.3,
            on_state=self._on_state,
            on_events=self._on_events,
            on_connection=self._on_connection,
        )
        self.start_poller = start_poller
        self._subscribers: set[asyncio.Queue] = set()
        self._last_proactive = 0.0
        self._last_proactive_by_type: dict[str, float] = {}
        self._agent_lock = asyncio.Lock()

    # ---------- SSE 广播 ----------
    def broadcast(self, event: str, data: Any) -> None:
        payload = json.dumps({"event": event, "data": data}, ensure_ascii=False)
        for q in list(self._subscribers):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass

    async def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    # ---------- 桥接回调 ----------
    async def _on_state(self, state: dict[str, Any]) -> None:
        self.state = state
        self.broadcast("state", state)

    async def _on_connection(self, connected: bool) -> None:
        self.broadcast("connection", {"connected": connected})
        if not connected:
            self.add_system("与游戏模组的连接已断开")

    async def _on_events(self, events: list[dict[str, Any]]) -> None:
        proactive_events: list[dict[str, Any]] = []
        for ev in events:
            affected = self.session.handle_bridge_event(ev)
            if affected:
                self.broadcast("suggestion", affected.to_dict())
                self.add_system(f"建议执行结果：{affected.result_message}")
            etype = ev.get("type")
            if etype == "arrived":
                data = ev.get("data") or {}
                self.add_system(f"主角已到达 ({data.get('x')}, {data.get('y')})")
            elif etype == "move_failed":
                self.add_system(f"移动失败：{(ev.get('data') or {}).get('error', '')}")
            if etype in PROACTIVE_TYPES:
                proactive_events.append(ev)
        if proactive_events:
            await self.maybe_proactive(proactive_events)

    def add_system(self, text: str) -> None:
        msg = self.session.add_message("system", text, kind="system")
        self.broadcast("message", msg)

    # ---------- LLM 编排 ----------
    def _system_prompt(self) -> str:
        p = self.cfg.persona
        return (
            f"你是{p.name}，{p.description}\n"
            "规则：\n"
            "1. 你只能通过工具提议动作（propose_move_to / propose_stop），工具只生成建议卡，玩家在网页确认后才会执行；不要声称你已经执行了任何动作。\n"
            "2. 一次最多提议一个动作。坐标必须来自当前状态或玩家明确给出的数字，不要编造。\n"
            "3. 如果玩家只是聊天，就正常用中文简洁回复，不要强行提议动作。\n"
            "4. 动作建议请在工具调用的 reason 里写清一句话理由，文本里也可以简短说明。\n"
            "5. 不在地图上、正在战斗或被 UI 阻挡时，不要提议移动。\n"
            "能力边界（均已实测，见 docs/companion-guide.md）：\n"
            "6. 对话/战斗进行中不要提议移动；刚退出战斗时 battleActive 可能残留，请以 inMap/scene 为准判断是否在地图。\n"
            "7. 目标格不可达（历史上卡住或地形阻挡，如向东山地）时，优先建议可达的邻近格，不要反复建议同一不可达坐标。\n"
            "8. 你目前只能提议移动和停下；吃丹药、给予物品、攻击等动作尚无提议工具，可以在文字里提醒玩家（如血低时背包有回血丹），但不要声称能直接执行。\n"
            "9. 需要点击类操作时（对话选项、确认按钮），只能引用状态里真实出现过的文字；状态里没有的界面内容不要猜测。"
        )

    def _build_messages(self, extra_system: str | None = None) -> list[dict[str, Any]]:
        # 合并为单条开头 system：部分本地模型模板（如 Ollama Jinja）要求 system 只能在最前面。
        system = self._system_prompt() + f"\n当前游戏状态：{json.dumps(self.state, ensure_ascii=False)}"
        if extra_system:
            system += f"\n{extra_system}"
        msgs: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for m in self.session.recent(20):
            role = "assistant" if m["role"] == "assistant" else "user"
            msgs.append({"role": role, "content": m["text"]})
        return msgs

    async def agent_turn(self, user_text: str | None = None, extra_system: str | None = None) -> dict[str, Any]:
        """运行一轮 LLM：产出助手回复和（可能的）建议卡。返回 {reply, suggestion}。"""
        async with self._agent_lock:
            if user_text is not None:
                self.session.add_message("user", user_text)
            messages = self._build_messages(extra_system)
            try:
                result = await self.llm.chat(messages)
            except Exception as exc:  # noqa: BLE001
                text = f"暂时连不上 AI 服务（{exc}）。游戏状态我还在监控，恢复后可以继续聊。"
                msg = self.session.add_message("assistant", text)
                self.broadcast("message", msg)
                return {"reply": text, "suggestion": None, "error": str(exc)}

            reply = result.text or ""
            suggestion = None
            for tc in result.tool_calls[:1]:  # 一次最多一张卡
                validated = validate_tool_call(tc.get("name"), tc.get("args"), self.state)
                if validated is None:
                    log.warning("invalid tool call discarded: %s %s", tc.get("name"), tc.get("args"))
                    continue
                type_, args, reason = validated
                suggestion = self.session.create_suggestion(type_, args, reason, self.state)
                self.broadcast("suggestion", suggestion.to_dict())
                break

            if not reply and suggestion:
                if suggestion.type == "move_to":
                    reply = f"我建议走到 ({suggestion.args.get('x')}, {suggestion.args.get('y')})：{suggestion.reason}。确认后才会出发。"
                else:
                    reply = f"我建议先停下：{suggestion.reason}。确认后才会执行。"
            if reply:
                msg = self.session.add_message("assistant", reply)
                self.broadcast("message", msg)
            return {"reply": reply, "suggestion": suggestion.to_dict() if suggestion else None, "error": None}

    async def maybe_proactive(self, events: list[dict[str, Any]]) -> None:
        if not self.cfg.proactive.enabled:
            return
        now = time.monotonic()
        if now - self._last_proactive < self.cfg.proactive.min_interval_sec:
            return
        # 同类型冷却：取第一个满足冷却条件的事件触发
        chosen = None
        for ev in events:
            etype = str(ev.get("type"))
            if now - self._last_proactive_by_type.get(etype, 0.0) >= self.cfg.proactive.per_type_cooldown_sec:
                chosen = ev
                break
        if chosen is None:
            return
        self._last_proactive = now
        self._last_proactive_by_type[str(chosen.get("type"))] = now
        desc = {
            "hp_low": "玩家血量较低了",
            "hp_recovered": "玩家血量恢复了",
            "battle_started": "进入战斗了",
            "battle_ended": "战斗结束了",
            "scene_changed": "场景发生变化了",
        }.get(str(chosen.get("type")), "游戏状态发生了变化")
        await self.agent_turn(
            extra_system=f"发生了主动事件：{desc}（{json.dumps(chosen.get('data') or {}, ensure_ascii=False)}）。请简短回应；如果需要移动才能帮上忙，可以提议一张建议卡，不需要就只回复一句话也可以。"
        )

    # ---------- 生命周期 ----------
    async def start(self) -> None:
        if self.start_poller:
            self.poller.start()

    async def stop(self) -> None:
        await self.poller.stop()
        close = getattr(self.bridge, "close", None)
        if close:
            try:
                await close()
            except Exception:
                pass


def create_app(cfg: CompanionConfig | None = None, bridge: Any = None, llm: Any = None, start_poller: bool = True) -> FastAPI:
    cfg = cfg or load_config()
    pb = load_playbook()
    service = CompanionService(cfg, bridge=bridge, llm=llm, start_poller=start_poller)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await service.start()
        try:
            yield
        finally:
            await service.stop()

    app = FastAPI(title="ggbh-companion", lifespan=lifespan)
    app.state.service = service

    static_dir = Path(__file__).resolve().parent.parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/")
    async def index():
        page = static_dir / "index.html"
        if page.exists():
            return FileResponse(str(page))
        return JSONResponse({"ok": False, "error": "静态页面不存在"}, status_code=404)

    @app.get("/api/status")
    async def status():
        pending = service.session.pending_suggestion()
        return {
            "ok": True,
            "connected": service.poller.connected,
            "state": service.state,
            "llmConfigured": service.llm.configured,
            "bridgeUrl": cfg.bridge_url,
            "pendingSuggestion": pending.to_dict() if pending else None,
            "messages": service.session.recent(50),
        }

    @app.get("/api/dashboard")
    async def dashboard():
        """实时观测面板：任务/角色/界面/背包/记忆/agent 动作流，按结构分类。"""
        out = {"ok": True, "connected": service.poller.connected,
               "updated": time.strftime("%H:%M:%S")}
        st = service.state or {}
        pl = st.get("player") or {}
        out["scene"] = st.get("scene")
        out["player"] = {"x": pl.get("x"), "y": pl.get("y"), "hp": pl.get("hp"),
                         "hpMax": pl.get("hpMax"), "exp": pl.get("exp"), "dead": pl.get("dead")}
        out["flags"] = {"inMap": st.get("inMap"), "uiBlocking": st.get("uiBlocking"),
                        "battleActive": st.get("battleActive")}

        async def fetch(type_, args=None):
            try:
                r = await service.bridge.send_command(f"dash-{int(time.time() * 1000)}", type_, args or {})
                if r.get("ok"):
                    d = r.get("data")
                    return d if isinstance(d, dict) else {}
            except Exception:
                pass
            return {}

        quests = (await fetch("probe_quests")).get("quests") or []
        out["quests"] = quests[:3]
        bag = await fetch("probe_bag")
        props = bag.get("allProps") or []
        items = [{"name": (p.get("name") or ("#%s" % p.get("propsID"))),
                  "propsID": p.get("propsID"), "count": p.get("count")} for p in props]
        out["bag"] = {"total": len(items),
                      "lingshi": next((p.get("count") for p in props if p.get("propsID") == 10001), None),
                      "items": sorted(items, key=lambda i: -(i["count"] or 0))[:60]}

        snap = (await fetch("ui_snapshot")).get("uis") or []
        uis, xiuwei, bottleneck = [], None, False
        for u in snap:
            if not u.get("active"):
                continue
            texts = [str(t)[:40] for t in (u.get("texts") or [])][:14]
            labels = []
            for e in (u.get("elements") or []):
                t = str(e.get("text") or "").replace(" ", "")
                if e.get("active") and e.get("interactable") and e.get("text") and len(labels) < 10:
                    labels.append(f"[{e.get('kind')}]{str(e.get('text'))[:14]}")
                if t.startswith("修为：") or t.startswith("修为:"):
                    try:
                        ab = t.replace("修为：", "").replace("修为:", "").split("/")
                        xiuwei = [int(ab[0]), int(ab[1])]
                    except Exception:
                        pass
            if any("陷入瓶颈" in s for s in texts):
                bottleneck = True
            uis.append({"ui": u.get("uiName") or u.get("type") or "?",
                        "texts": texts, "elements": labels})
        out["uis"] = uis
        out["xiuwei"] = xiuwei
        out["bottleneck"] = bottleneck
        names = [x["ui"] for x in uis]
        if st.get("scene") == "Battle" or st.get("battleActive"):
            out["phase"] = "battle"
        else:
            blocking = [n for n in names if ui_key(n).startswith(BLOCKING_UIS)]
            out["phase"] = ("ui:" + "+".join(blocking[:2])) if blocking else (
                "ui_block" if st.get("uiBlocking") else "map")

        attrs = (await fetch("attrs", {"match": "grade"})).get("attrs") or []
        grade_id = next((a.get("value") for a in attrs if "grade" in str(a.get("field") or "").lower()), None)
        gname = (pb.get("grades") or {}).get(str(grade_id), "")
        out["grade"] = f"{gname}({grade_id})" if grade_id is not None else None

        try:
            out["memory"] = memory_mod.digest(max_items=20)
        except Exception:
            out["memory"] = {}
        out["agent"] = agent_tail()
        return out

    @app.post("/api/chat")
    async def chat(request: Request):
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "请求必须是 JSON"}, status_code=400)
        text = str(body.get("text") or "").strip()
        if not text:
            return JSONResponse({"ok": False, "error": "消息不能为空"}, status_code=400)
        if len(text) > 4000:
            return JSONResponse({"ok": False, "error": "消息过长（上限 4000 字）"}, status_code=400)
        result = await service.agent_turn(user_text=text)
        return {"ok": result.get("error") is None, "reply": result["reply"], "suggestion": result["suggestion"], "error": result.get("error")}

    @app.post("/api/proactive/trigger")
    async def proactive_trigger():
        await service.agent_turn(extra_system="这是手动触发的主动观察：请看一下当前状态，简短回应即可，需要时可以提议移动。")
        return {"ok": True}

    @app.post("/api/suggestions/{sid}/confirm")
    async def confirm(sid: str):
        s = service.session.get_suggestion(sid, service.state)
        if s is None:
            return JSONResponse({"ok": False, "error": "建议不存在"}, status_code=404)
        s = await service.session.confirm(sid, service.bridge, service.state)
        service.broadcast("suggestion", s.to_dict())
        return {"ok": s.status in ("confirmed", "executed"), "suggestion": s.to_dict()}

    @app.post("/api/suggestions/{sid}/reject")
    async def reject(sid: str):
        s = service.session.get_suggestion(sid, service.state)
        if s is None:
            return JSONResponse({"ok": False, "error": "建议不存在"}, status_code=404)
        s = service.session.reject(sid)
        service.broadcast("suggestion", s.to_dict())
        if s.status == "rejected":
            service.session.add_message("system", f"玩家忽略了建议：{s.reason}", kind="system")
            service.broadcast("message", service.session.messages[-1])
        return {"ok": True, "suggestion": s.to_dict()}

    @app.get("/api/events")
    async def events():
        queue = await service.subscribe()

        async def stream():
            try:
                # 先推送一次快照
                snapshot = {
                    "event": "snapshot",
                    "data": {
                        "connected": service.poller.connected,
                        "state": service.state,
                        "llmConfigured": service.llm.configured,
                        "messages": service.session.recent(50),
                    },
                }
                yield f"data: {json.dumps(snapshot, ensure_ascii=False)}\n\n"
                while True:
                    try:
                        payload = await asyncio.wait_for(queue.get(), timeout=15)
                        yield f"data: {payload}\n\n"
                    except asyncio.TimeoutError:
                        yield ": ping\n\n"
            finally:
                service.unsubscribe(queue)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    return app


app = create_app()
