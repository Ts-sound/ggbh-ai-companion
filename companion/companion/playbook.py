# -*- coding: utf-8 -*-
"""playbook.json 装载器（机器可读知识库）。"""
from __future__ import annotations

import json
from pathlib import Path

PB_PATH = Path(__file__).resolve().parent.parent / "playbook.json"


def load_playbook() -> dict:
    return json.loads(PB_PATH.read_text(encoding="utf-8"))
