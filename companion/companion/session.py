from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Suggestion:
    id: str
    type: str  # move_to / stop
    args: dict[str, Any]
    reason: str
    status: str = "pending"  # pending/confirmed/rejected/expired/stale/executed/failed
    created_at: float = field(default_factory=time.time)
    command_id: str | None = None
    result_message: str = ""
    scene_signature: tuple | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "args": dict(self.args),
            "reason": self.reason,
            "status": self.status,
            "createdAt": int(self.created_at * 1000),
            "commandId": self.command_id,
            "resultMessage": self.result_message,
        }


def scene_signature(state: dict[str, Any]) -> tuple:
    m = state.get("map") if isinstance(state.get("map"), dict) else {}
    return (state.get("scene"), m.get("areaId"), bool(state.get("inMap")))


class Session:
    def __init__(self, max_messages: int = 200, suggestion_ttl_sec: float = 120.0):
        self.messages: list[dict[str, Any]] = []
        self.suggestions: dict[str, Suggestion] = {}
        self.max_messages = max_messages
        self.suggestion_ttl_sec = suggestion_ttl_sec

    # ---- 消息 ----
    def add_message(self, role: str, text: str, kind: str = "chat") -> dict[str, Any]:
        msg = {"id": uuid.uuid4().hex, "role": role, "text": text, "kind": kind, "ts": int(time.time() * 1000)}
        self.messages.append(msg)
        if len(self.messages) > self.max_messages:
            self.messages = self.messages[-self.max_messages:]
        return msg

    def recent(self, n: int = 20) -> list[dict[str, Any]]:
        return list(self.messages[-n:])

    # ---- 建议 ----
    def pending_suggestion(self) -> Suggestion | None:
        for s in self.suggestions.values():
            if s.status == "pending":
                return s
        return None

    def create_suggestion(self, type_: str, args: dict[str, Any], reason: str, state: dict[str, Any]) -> Suggestion:
        # 同一时间最多 1 张 pending：旧卡过期。
        old = self.pending_suggestion()
        if old:
            old.status = "expired"
            old.result_message = "已被新的建议替代"
        s = Suggestion(
            id=uuid.uuid4().hex,
            type=type_,
            args=dict(args),
            reason=reason,
            scene_signature=scene_signature(state),
        )
        self.suggestions[s.id] = s
        return s

    def check_expiry(self, suggestion: Suggestion, state: dict[str, Any]) -> Suggestion:
        if suggestion.status == "pending":
            if time.time() - suggestion.created_at > self.suggestion_ttl_sec:
                suggestion.status = "expired"
                suggestion.result_message = "建议已过期"
            elif suggestion.scene_signature is not None and scene_signature(state) != suggestion.scene_signature:
                suggestion.status = "stale"
                suggestion.result_message = "场景已变化，建议失效"
        return suggestion

    def get_suggestion(self, sid: str, state: dict[str, Any]) -> Suggestion | None:
        s = self.suggestions.get(sid)
        if s:
            self.check_expiry(s, state)
        return s

    def reject(self, sid: str) -> Suggestion | None:
        s = self.suggestions.get(sid)
        if s and s.status == "pending":
            s.status = "rejected"
            s.result_message = "玩家已忽略该建议"
        return s

    async def confirm(self, sid: str, bridge: Any, state: dict[str, Any]) -> Suggestion | None:
        """确认并执行。幂等：已处理过的卡片直接返回当前状态，不重复发命令。"""
        s = self.get_suggestion(sid, state)
        if s is None:
            return None
        if s.status != "pending":
            return s  # 已确认/已拒绝/已过期：幂等返回
        s.command_id = f"cmd-{uuid.uuid4().hex[:12]}"
        try:
            resp = await bridge.send_command(s.command_id, s.type, dict(s.args))
        except Exception as exc:  # noqa: BLE001
            s.status = "failed"
            s.result_message = f"发送命令失败：{exc}"
            return s
        if isinstance(resp, dict) and resp.get("ok"):
            s.status = "confirmed"
            s.result_message = "已发送，等待结果"
        else:
            s.status = "failed"
            err = (resp or {}).get("error", "rejected") if isinstance(resp, dict) else "rejected"
            msg = (resp or {}).get("message", "") if isinstance(resp, dict) else ""
            s.result_message = f"模组拒绝执行（{err}）{': ' + msg if msg else ''}"
        return s

    def handle_bridge_event(self, event: dict[str, Any]) -> Suggestion | None:
        """根据模组移动事件完成进行中的卡片，并返回受影响的卡片（如有）。"""
        etype = event.get("type")
        if etype not in ("arrived", "move_failed", "stopped"):
            return None
        for s in self.suggestions.values():
            if s.status == "confirmed":
                if etype == "arrived":
                    s.status = "executed"
                    data = event.get("data") or {}
                    s.result_message = f"已到达 ({data.get('x')}, {data.get('y')})"
                elif etype == "move_failed":
                    s.status = "failed"
                    s.result_message = f"移动失败：{(event.get('data') or {}).get('error', '')}"
                else:
                    s.status = "failed"
                    s.result_message = "移动已停止"
                return s
        return None
