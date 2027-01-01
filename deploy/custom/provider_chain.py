"""让 ChainedAIClient 跳过尚未配置 API Key 的备用模型（纯新增模块）。"""

from __future__ import annotations

import logging
import os


def install() -> None:
    from src.ai.client import ChainedAIClient

    if getattr(ChainedAIClient, "_skip_unready_installed", False):
        return

    original_init = ChainedAIClient.__init__

    def __init__(self, configs, clients=None, client_factory=None):
        if clients is None:
            usable = [
                cfg
                for cfg in configs
                if not cfg.api_key_env or os.getenv(cfg.api_key_env, "").strip()
            ]
            if usable and len(usable) != len(configs):
                skipped = [
                    cfg.api_key_env or cfg.provider.value
                    for cfg in configs
                    if cfg not in usable
                ]
                logging.getLogger("horizon.provider_chain").warning(
                    "Skipping unready providers (missing API key): %s",
                    ", ".join(skipped),
                )
                configs = usable
        original_init(self, configs, clients=clients, client_factory=client_factory)

    ChainedAIClient.__init__ = __init__
    ChainedAIClient._skip_unready_installed = True
