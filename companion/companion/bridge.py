from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable, Awaitable

import httpx

log = logging.getLogger(__name__)


class BridgeClient:
    """模组桥接客户端。测试时可整体替换为假实现，只需同样两个异步方法。"""

    def __init__(self, base_url: str, timeout: float = 2.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    async def get_state(self, since: int) -> dict[str, Any]:
        client = await self._get_client()
        resp = await client.get(f"{self.base_url}/state", params={"since": since})
        resp.raise_for_status()
        return resp.json()

    async def send_command(self, command_id: str, type_: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        client = await self._get_client()
        payload = {"id": command_id, "type": type_, "args": args or {}}
        resp = await client.post(f"{self.base_url}/command", json=payload)
        resp.raise_for_status()
        return resp.json()


class BridgePoller:
    """周期轮询模组状态与事件，支持断线退避与 seq 重置。"""

    def __init__(
        self,
        client: Any,
        interval: float = 0.3,
        on_state: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
        on_events: Callable[[list[dict[str, Any]]], Awaitable[None]] | None = None,
        on_connection: Callable[[bool], Awaitable[None]] | None = None,
    ):
        self.client = client
        self.interval = interval
        self.on_state = on_state
        self.on_events = on_events
        self.on_connection = on_connection
        self.seq = 0
        self.state: dict[str, Any] = {}
        self.connected = False
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self._last_error_at = 0.0

    async def poll_once(self) -> bool:
        """执行一次轮询；失败返回 False，成功返回 True。便于测试直接调用。"""
        try:
            data = await self.client.get_state(self.seq)
        except Exception as exc:  # noqa: BLE001 - 轮询失败只标记断开
            was = self.connected
            self.connected = False
            now = time.monotonic()
            if now - self._last_error_at > 10:
                self._last_error_at = now
                log.debug("bridge poll failed: %s", exc)
            if was and self.on_connection:
                await self.on_connection(False)
            return False

        was_connected = self.connected
        self.connected = True
        new_seq = int(data.get("seq", self.seq))
        # 模组重启时 seq 归零：视为新游标，本轮事件从 since=0 重新读。
        if new_seq < self.seq:
            self.seq = 0
            try:
                data = await self.client.get_state(0)
                new_seq = int(data.get("seq", self.seq))
            except Exception:
                self.connected = False
                if was_connected and self.on_connection:
                    await self.on_connection(False)
                return False

        self.seq = new_seq
        if isinstance(data.get("state"), dict):
            self.state = data["state"]
        events = data.get("events") if isinstance(data.get("events"), list) else []

        if not was_connected and self.on_connection:
            await self.on_connection(True)
        if self.on_state:
            await self.on_state(self.state)
        if events and self.on_events:
            await self.on_events(events)
        return True

    async def run(self) -> None:
        self._stop.clear()
        while not self._stop.is_set():
            ok = await self.poll_once()
            wait = self.interval if ok else 1.0
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=wait)
            except asyncio.TimeoutError:
                pass

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run())

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=2)
            except Exception:
                self._task.cancel()
            self._task = None
