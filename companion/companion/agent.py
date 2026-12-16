# -*- coding: utf-8 -*-
"""Agent 运行器：observe → prompt → LLM → 解析 → 校验 → 执行 → 审计。

小模型每步只输出一个动作（封闭 catalog），runner 负责校验与确定性执行；
解析失败/越界动作一律拒绝并反馈，绝不盲执行。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from . import catalog
from . import memory
from .bridge_sync import SyncBridge
from .observe import build_observe
from .playbook import load_playbook
from .protocol import parse, render_menu, system_prompt, user_prompt

AUDIT_DIR = Path(__file__).resolve().parent.parent / "agent_runs"


def sync_llm_chat(llm_cfg, messages: list, temperature: float = 0.1, max_tokens: int = 220) -> str:
    """OpenAI 兼容同步调用；先带 response_format，被拒则去掉重试。"""
    url = f"{llm_cfg.base_url}/chat/completions"
    payload = {"model": llm_cfg.model, "messages": messages,
               "temperature": temperature, "max_tokens": max_tokens}
    last_exc = None
    for extra in ({"response_format": {"type": "json_object"}}, None):
        body = dict(payload)
        if extra:
            body.update(extra)
        try:
            r = httpx.post(url, json=body, timeout=llm_cfg.timeout_sec)
            r.raise_for_status()
            data = r.json()
            return str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            continue
    raise RuntimeError(f"LLM 调用失败: {last_exc}")


@dataclass
class AgentConfig:
    max_steps: int = 40
    step_gap_sec: float = 1.0
    rate_per_min: int = 30
    menu_mode: bool = False


class AgentRunner:
    def __init__(self, cfg, bridge=None, llm_chat=None, pb: dict | None = None,
                 agent_cfg: AgentConfig | None = None):
        self.cfg = cfg
        self.bridge = bridge if bridge is not None else SyncBridge(cfg.bridge_url)
        self.llm_chat = llm_chat or (lambda msgs: sync_llm_chat(cfg.llm, msgs))
        self.pb = pb or load_playbook()
        self.acfg = agent_cfg or AgentConfig()
        self.history: list = []
        self.steps: list = []
        self._stamps: list = []
        AUDIT_DIR.mkdir(exist_ok=True)
        self._audit_file = AUDIT_DIR / f"run_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"

    # ---------- 观测 ----------
    def observe(self) -> dict:
        ob = build_observe(self.bridge, self.pb)
        ctx = catalog.Ctx(self.bridge, ob, self.pb)
        ob["affordances"] = catalog.affordances(ctx)
        mem = memory.digest()
        if mem:
            ob["view"]["memory"] = mem
        return ob

    # ---------- 单步 ----------
    def step(self, goal: str) -> dict:
        ob = self.observe()
        if not ob["raw"].get("state"):
            result = {"action": None, "args": {}, "ok": False,
                      "code": "E_BRIDGE_DOWN", "msg": "桥接无响应"}
            self._audit(ob, [], "", None, result, 0)
            return {"observe": ob["view"], "affordances": [], "raw_llm": "", "choice": None,
                    "result": result}
        affs = ob.get("affordances") or []
        sys_p = system_prompt(goal, ob["view"].get("hint") or "", self.pb.get("pitfalls") or [],
                              self.pb.get("scenes") or [])
        if self.acfg.menu_mode:
            usr_p = render_menu(ob["view"], affs)
        else:
            usr_p = user_prompt(ob["view"], affs, self.history)
        t0 = time.time()
        raw = self.llm_chat([{"role": "system", "content": sys_p}, {"role": "user", "content": usr_p}])
        latency_ms = int((time.time() - t0) * 1000)
        choice = parse(raw, affs, menu_mode=self.acfg.menu_mode)

        if choice is None:
            result = {"action": None, "args": {}, "ok": False, "code": "E_PARSE",
                      "msg": "无法解析模型输出", "raw": (raw or "")[:300]}
        else:
            name = str(choice.get("action") or "")
            args = choice.get("args") or {}
            if name == "finish":
                result = {"action": "finish", "args": {}, "ok": True, "code": "FINISH",
                          "msg": str(choice.get("reason") or "")[:120]}
            elif not any(a.get("action") == name for a in affs):
                result = {"action": name, "args": args, "ok": False, "code": "E_INVALID_ARG",
                          "msg": f"动作不在可用清单: {name}"}
            else:
                ctx = catalog.Ctx(self.bridge, ob, self.pb)
                res = catalog.execute(ctx, name, args)
                result = {"action": name, "args": args,
                          "reason": str(choice.get("reason") or "")[:120], **res.to_dict()}

        h = {"action": result.get("action") or "?", "ok": bool(result.get("ok")),
             "code": str(result.get("code") or ""), "msg": str(result.get("msg") or "")[:80]}
        self.history.append(h)
        self.steps.append({"t": time.time(), "phase": ob["view"].get("phase"),
                           "grade": ob["view"].get("grade"),
                           "quest": (ob["view"].get("quest") or {}).get("title"),
                           "result": result})
        self._audit(ob, affs, raw, choice, result, latency_ms)
        self._rate_guard()
        time.sleep(self.acfg.step_gap_sec)
        return {"observe": ob["view"], "affordances": affs, "raw_llm": raw,
                "choice": choice, "result": result}

    # ---------- 连续运行 ----------
    def run(self, goal: str, max_steps=None, on_step=None) -> dict:
        n = max_steps or self.acfg.max_steps
        stopped, steps = "max_steps", 0
        self._audit_line({"type": "run", "t": time.strftime("%Y-%m-%d %H:%M:%S"),
                          "goal": goal, "max_steps": n, "menu_mode": self.acfg.menu_mode,
                          "model": self.cfg.llm.model, "bridge": self.cfg.bridge_url})
        for i in range(n):
            out = self.step(goal)
            steps = i + 1
            if on_step:
                try:
                    on_step(i + 1, out)
                except Exception:
                    pass
            r = out["result"]
            if r.get("code") == "FINISH" or r.get("action") == "finish":
                stopped = "finish"
                break
            if r.get("code") == "E_BRIDGE_DOWN":
                stopped = "bridge_down"
                break
            if steps >= 4:
                keys = {(s["result"].get("action"),
                         json.dumps(s["result"].get("args") or {}, sort_keys=True, ensure_ascii=False))
                        for s in self.steps[-4:]}
                if len(keys) == 1 and next(iter(keys))[0] is not None:
                    stopped = "loop"
                    break
            recent = self.history[-3:]
            if len(recent) >= 3 and all(
                    not h.get("ok") and h.get("code") in ("E_PARSE", "E_INVALID_ARG") for h in recent):
                stopped = "stuck"
                break
        try:
            last = self.steps[-1] if self.steps else {}
            memory.append_log(f"{goal} -> {stopped}({steps}步) 境界:{last.get('grade')} "
                              f"任务:{last.get('quest')}")
        except Exception:
            pass
        return {"stopped": stopped, "steps": steps}

    # ---------- 内部 ----------
    def _rate_guard(self) -> None:
        now = time.time()
        self._stamps.append(now)
        window = [t for t in self._stamps if now - t <= 60]
        self._stamps = window[-(self.acfg.rate_per_min + 1):]
        if len(window) > self.acfg.rate_per_min:
            time.sleep(2.0)

    def _audit_line(self, rec: dict) -> None:
        try:
            with self._audit_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass

    def _audit(self, ob, affs, raw, choice, result, latency_ms) -> None:
        """事后检查记录：模型读了哪些数据 / 原样输出什么 / 解析与执行结果。"""
        self._audit_line({
            "type": "step", "t": time.strftime("%H:%M:%S"),
            "phase": ob["view"].get("phase"), "latency_ms": latency_ms,
            "read": {"view": ob["view"], "affordances": affs, "history_tail": self.history[-8:]},
            "llm_raw": (raw or "")[:2000],
            "choice": choice, "result": result,
        })
