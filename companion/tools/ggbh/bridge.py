"""桥接 HTTP 客户端：封装模组 CompanionBridge 的 /state 与 /command。

模组监听 127.0.0.1:18765（回环）。改端口可用环境变量 GGBH_BRIDGE。
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import httpx

BRIDGE = os.environ.get("GGBH_BRIDGE", "http://127.0.0.1:18765")
# companion/ 目录（tools/ggbh/bridge.py → 上两级）
COMPANION_ROOT = Path(__file__).resolve().parents[2]


def cmd(t: str, a: dict | None = None, timeout: int = 30):
    """发一条桥接命令，返回完整 JSON（含 ok/data/error）。"""
    r = httpx.post(
        f"{BRIDGE}/command",
        json={"id": f"ctl-{int(time.time() * 1000)}", "type": t, "args": a or {}},
        timeout=timeout,
    )
    return r.json()


def state() -> dict:
    """读当前游戏状态（/state 的 state 字段）。"""
    return httpx.get(f"{BRIDGE}/state", params={"since": 0}, timeout=5).json().get("state") or {}


def health(timeout: int = 3) -> dict:
    return httpx.get(f"{BRIDGE}/health", timeout=timeout).json()
