# -*- coding: utf-8 -*-
"""本地小模型自主游玩 CLI（在 companion/ 目录运行）。

  uv run python tools/agent_cli.py obs
  uv run python tools/agent_cli.py step --goal "推进主线任务"
  uv run python tools/agent_cli.py run --goal "推进主线「突破金丹境」" --max-steps 40
  uv run python tools/agent_cli.py act --action add_exp --args '{"n":2}'
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from companion import catalog
from companion.agent import AgentConfig, AgentRunner
from companion.config import load_config


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["obs", "step", "run", "act"])
    ap.add_argument("--goal", default="推进当前主线任务")
    ap.add_argument("--max-steps", type=int, default=40)
    ap.add_argument("--action")
    ap.add_argument("--args", default="{}")
    ap.add_argument("--menu", action="store_true", help="小模型降级为编号菜单协议")
    a = ap.parse_args()

    cfg = load_config()
    runner = AgentRunner(cfg, agent_cfg=AgentConfig(menu_mode=a.menu))

    if a.mode == "obs":
        ob = runner.observe()
        print(json.dumps(ob["view"], ensure_ascii=False, indent=1))
        print("-- affordances --")
        print(json.dumps(ob["affordances"], ensure_ascii=False, indent=1))
        return 0

    if a.mode == "act":
        ob = runner.observe()
        ctx = catalog.Ctx(runner.bridge, ob, runner.pb)
        try:
            args = json.loads(a.args)
        except Exception:
            args = {}
        res = catalog.execute(ctx, a.action or "", args)
        print(json.dumps(res.to_dict(), ensure_ascii=False))
        return 0 if res.ok else 1

    if a.mode == "step":
        out = runner.step(a.goal)
        print("LLM>", (out["raw_llm"] or "")[:400])
        print("CHOICE>", json.dumps(out["choice"], ensure_ascii=False))
        print("RESULT>", json.dumps(out["result"], ensure_ascii=False)[:500])
        return 0

    # run
    def on_step(i, out):
        r = out["result"]
        extra = {k: v for k, v in r.items()
                 if k not in ("ok", "code", "msg", "action", "args", "reason", "raw")}
        state = "OK" if r.get("ok") else f"FAIL {r.get('code')} {str(r.get('msg'))[:80]}"
        print(f"#{i} [{out['observe'].get('phase')}] {r.get('action')} {state} {extra if extra else ''}",
              flush=True)

    summary = runner.run(a.goal, a.max_steps, on_step)
    print("SUMMARY>", json.dumps(summary, ensure_ascii=False))
    print("AUDIT>", runner._audit_file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
