"""启动同伴服务：uv run python server.py"""
import logging

import uvicorn

from companion.app import create_app
from companion.config import load_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

if __name__ == "__main__":
    cfg = load_config()
    logging.getLogger(__name__).info(
        "companion listening on http://%s:%s bridge=%s llm_configured=%s",
        cfg.host, cfg.port, cfg.bridge_url, cfg.llm.configured,
    )
    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port)
