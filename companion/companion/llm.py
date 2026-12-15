from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from .config import LLMConfig

log = logging.getLogger(__name__)


@dataclass
class LLMResult:
    text: str = ""
    tool_calls: list[dict[str, Any]] = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.tool_calls is None:
            self.tool_calls = []


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "propose_move_to",
            "description": "提议让主角走到指定地图格子。只生成建议卡，玩家确认后才执行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "x": {"type": "integer", "description": "目标格子 X 坐标"},
                    "y": {"type": "integer", "description": "目标格子 Y 坐标"},
                    "reason": {"type": "string", "description": "建议理由，一句话"},
                },
                "required": ["x", "y", "reason"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "propose_stop",
            "description": "提议停止主角当前移动。只生成建议卡，玩家确认后才执行。",
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "建议理由，一句话"},
                },
                "required": ["reason"],
            },
        },
    },
]


class LLMClient:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg

    @property
    def configured(self) -> bool:
        return self.cfg.configured

    async def chat(self, messages: list[dict[str, Any]]) -> LLMResult:
        """调用 OpenAI 兼容 chat/completions，返回文本与工具调用。"""
        if not self.configured:
            raise RuntimeError("LLM 未配置：请在 config.json 或环境变量中填写 baseUrl/model")
        url = f"{self.cfg.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.cfg.api_key:
            headers["Authorization"] = f"Bearer {self.cfg.api_key}"
        payload = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": self.cfg.temperature,
            "max_tokens": self.cfg.max_tokens,
            "tools": TOOLS,
        }
        async with httpx.AsyncClient(timeout=self.cfg.timeout_sec) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        result = LLMResult()
        try:
            choice = (data.get("choices") or [{}])[0]
            message = choice.get("message") or {}
            result.text = str(message.get("content") or "")
            for tc in message.get("tool_calls") or []:
                fn = tc.get("function") or {}
                name = fn.get("name")
                raw_args = fn.get("arguments") or {}
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args) if raw_args else {}
                    except Exception:
                        args = {}
                else:
                    args = raw_args
                result.tool_calls.append({"name": name, "args": args if isinstance(args, dict) else {}})
        except Exception as exc:  # noqa: BLE001
            log.warning("parse LLM response failed: %s", exc)
        return result
