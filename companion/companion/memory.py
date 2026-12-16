# -*- coding: utf-8 -*-
"""本地记忆模块（日记 + 备忘录）：模型的探索发现持久化，跨进程/跨会话保留。

- entries: 备忘录 key -> {value, source, updated, count}（材料ID/丹药品级/气运选择…）
- log: 日记（按时间追加的会话摘要；游戏重启回存档点后靠它恢复"玩到哪了"）
存 companion/memory.json，随仓库提交，像游戏日记一样积累。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

MEMORY_PATH = Path(__file__).resolve().parent.parent / "memory.json"
MAX_LOG = 200


def _load(path: Path | None = None) -> dict:
    p = path or MEMORY_PATH
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("entries", {})
            data.setdefault("log", [])
            return data
    except Exception:
        pass
    return {"entries": {}, "log": []}


def _save(data: dict, path: Path | None = None) -> None:
    p = path or MEMORY_PATH
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def remember(key: str, value: str, source: str = "model", path: Path | None = None) -> dict:
    """写备忘录：同 key 覆盖更新（count 记录更新次数）。"""
    data = _load(path)
    key = (key or "").strip()
    entry = data["entries"].get(key) or {"count": 0}
    entry.update({"value": str(value)[:300], "source": source,
                  "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                  "count": int(entry.get("count", 0)) + 1})
    data["entries"][key] = entry
    _save(data, path)
    return entry


def append_log(text: str, path: Path | None = None) -> None:
    """写日记：追加一条会话/进展摘要。"""
    data = _load(path)
    data["log"].append({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "text": str(text)[:300]})
    data["log"] = data["log"][-MAX_LOG:]
    _save(data, path)


def recall(q: str, path: Path | None = None) -> list:
    """按关键词查备忘录（key/value 子串匹配）。"""
    q = (q or "").strip()
    if not q:
        return []
    hits = []
    for k, v in _load(path)["entries"].items():
        if q in k or q in str(v.get("value", "")):
            hits.append(f"{k} = {v.get('value')}")
    return hits[:8]


def digest(max_items: int = 12, path: Path | None = None) -> dict:
    """给 prompt 的紧凑摘要：备忘录 + 最近日记。"""
    data = _load(path)
    memo = {}
    for k, v in list(data["entries"].items())[-max_items:]:
        memo[k] = str(v.get("value", ""))[:100]
    recent = [item.get("text", "")[:120] for item in data["log"][-5:]]
    out = {}
    if memo:
        out["memo"] = memo
    if recent:
        out["recent"] = recent
    return out
