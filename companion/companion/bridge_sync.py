# -*- coding: utf-8 -*-
"""同步桥接客户端（agent/CLI 用）：与 companion/bridge.py 同协议，但为同步调用。"""
from __future__ import annotations

import time

import httpx

# 禁读路径（读 Action/委托会卡死主线程，AGENTS 铁律）
FORBIDDEN_PATH_SUBSTR = ("onOKCall", "onClickCall", "onCall", "onChangeCall")


class SyncBridge:
    def __init__(self, base_url: str, timeout: float = 30.0):
        self.base_url = (base_url or "").rstrip("/")
        self.timeout = timeout
        self._client = httpx.Client(timeout=timeout)

    def cmd(self, type_: str, args: dict | None = None, timeout: float | None = None) -> dict:
        if type_ in ("get", "ui_get"):
            path = str((args or {}).get("path") or "")
            if any(s in path for s in FORBIDDEN_PATH_SUBSTR):
                return {"ok": False, "status": "rejected", "error": "forbidden_path",
                        "message": "禁止读取委托/Action 字段"}
        payload = {"id": f"agent-{int(time.time() * 1000)}", "type": type_, "args": args or {}}
        try:
            r = self._client.post(f"{self.base_url}/command", json=payload,
                                  timeout=timeout or self.timeout)
            return r.json()
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "status": "error", "error": "bridge_down", "message": str(exc)}

    def state(self, timeout: float | None = None) -> dict:
        try:
            r = self._client.get(f"{self.base_url}/state", params={"since": 0},
                                 timeout=timeout or min(self.timeout, 5.0))
            return r.json().get("state") or {}
        except Exception:  # noqa: BLE001
            return {}

    def close(self) -> None:
        try:
            self._client.close()
        except Exception:
            pass
