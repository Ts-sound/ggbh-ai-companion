from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class LLMConfig:
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    temperature: float = 0.7
    max_tokens: int = 800
    timeout_sec: float = 60.0

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)


@dataclass
class PersonaConfig:
    name: str = "小灵"
    description: str = "陪伴玩家探索鬼谷八荒的同伴，说话简洁、有自己的判断，不替玩家做决定。"


@dataclass
class ProactiveConfig:
    enabled: bool = True
    min_interval_sec: float = 20.0
    per_type_cooldown_sec: float = 60.0


@dataclass
class CompanionConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    bridge_url: str = "http://127.0.0.1:18765"
    llm: LLMConfig = field(default_factory=LLMConfig)
    persona: PersonaConfig = field(default_factory=PersonaConfig)
    proactive: ProactiveConfig = field(default_factory=ProactiveConfig)

    def public_dict(self) -> dict:
        return {
            "port": self.port,
            "bridgeUrl": self.bridge_url,
            "llmConfigured": self.llm.configured,
            "llmModel": self.llm.model,
            "personaName": self.persona.name,
            "proactiveEnabled": self.proactive.enabled,
        }


def _load_json(path: Path) -> dict:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    return {}


def load_config(config_path: str | None = None) -> CompanionConfig:
    root = Path(__file__).resolve().parent.parent
    path = Path(config_path) if config_path else root / "config.json"
    raw = _load_json(path)

    cfg = CompanionConfig()
    cfg.host = str(raw.get("host", cfg.host))
    try:
        cfg.port = int(raw.get("port", cfg.port))
    except Exception:
        pass
    cfg.bridge_url = str(raw.get("bridgeUrl", cfg.bridge_url)).rstrip("/")

    llm_raw = raw.get("llm") if isinstance(raw.get("llm"), dict) else {}
    cfg.llm.base_url = str(llm_raw.get("baseUrl", "")).rstrip("/")
    cfg.llm.api_key = str(llm_raw.get("apiKey", ""))
    cfg.llm.model = str(llm_raw.get("model", ""))
    try:
        cfg.llm.temperature = float(llm_raw.get("temperature", cfg.llm.temperature))
        cfg.llm.max_tokens = int(llm_raw.get("maxTokens", cfg.llm.max_tokens))
        cfg.llm.timeout_sec = float(llm_raw.get("timeoutSec", cfg.llm.timeout_sec))
    except Exception:
        pass

    persona_raw = raw.get("persona") if isinstance(raw.get("persona"), dict) else {}
    cfg.persona.name = str(persona_raw.get("name", cfg.persona.name))
    cfg.persona.description = str(persona_raw.get("description", cfg.persona.description))

    proactive_raw = raw.get("proactive") if isinstance(raw.get("proactive"), dict) else {}
    cfg.proactive.enabled = bool(proactive_raw.get("enabled", cfg.proactive.enabled))
    try:
        cfg.proactive.min_interval_sec = float(proactive_raw.get("minIntervalSec", cfg.proactive.min_interval_sec))
        cfg.proactive.per_type_cooldown_sec = float(proactive_raw.get("perTypeCooldownSec", cfg.proactive.per_type_cooldown_sec))
    except Exception:
        pass

    # 环境变量覆盖（优先于文件），Key 只存在这里，不落日志。
    if os.environ.get("COMPANION_LLM_BASE_URL"):
        cfg.llm.base_url = os.environ["COMPANION_LLM_BASE_URL"].rstrip("/")
    if os.environ.get("COMPANION_LLM_API_KEY"):
        cfg.llm.api_key = os.environ["COMPANION_LLM_API_KEY"]
    if os.environ.get("COMPANION_LLM_MODEL"):
        cfg.llm.model = os.environ["COMPANION_LLM_MODEL"]
    if os.environ.get("COMPANION_BRIDGE_URL"):
        cfg.bridge_url = os.environ["COMPANION_BRIDGE_URL"].rstrip("/")
    return cfg
