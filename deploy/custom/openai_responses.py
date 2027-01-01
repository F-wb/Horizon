"""OpenAI Responses API（/responses）适配（纯新增模块，不修改 Horizon 上游源码）。

- OPENAI_API_MODE=responses 时启用。
- OPENAI_RESPONSES_HOSTS 可限定哪些 base_url 走 Responses 协议（逗号分隔）；
  未设置时所有 OpenAI 兼容模型都走 Responses。
- 其他模型走标准 Chat Completions；如果接口返回“仅开放 Responses 协议”，
  会自动切换为 Responses 重试一次。
"""

from __future__ import annotations

import os


def enabled() -> bool:
    return os.environ.get("OPENAI_API_MODE", "").strip().lower() == "responses"


def _responses_hosts() -> list[str] | None:
    raw = os.environ.get("OPENAI_RESPONSES_HOSTS", "").strip()
    if not raw:
        return None
    return [host.strip().lower() for host in raw.split(",") if host.strip()]


def _should_use_responses(config, instance=None) -> bool:
    if getattr(instance, "_responses_forced", False):
        return True
    if not enabled():
        return False
    hosts = _responses_hosts()
    if hosts is None:
        return True
    base_url = (getattr(config, "base_url", None) or "").lower()
    return any(host in base_url for host in hosts)


def _responses_required(exc: Exception) -> bool:
    message = str(exc).lower()
    if "responses" not in message:
        return False
    return any(
        marker in message
        for marker in (
            "/responses",
            "only",
            "仅开放",
            "switch",
            "切换",
            "protocol",
            "协议",
        )
    )


def _extract_text(response) -> str:
    text = getattr(response, "output_text", None)
    if text:
        return text
    parts: list[str] = []
    for item in getattr(response, "output", []) or []:
        for content in getattr(item, "content", []) or []:
            value = getattr(content, "text", None)
            if value:
                parts.append(value)
    return "".join(parts)


def _temperature_unsupported(message: str) -> bool:
    lowered = message.lower()
    return "temperature" in lowered and any(
        marker in lowered
        for marker in (
            "unsupported",
            "not support",
            "not permitted",
            "extra inputs",
            "unknown parameter",
        )
    )


async def _complete_responses(self, system, user, temperature=None, max_tokens=None):
    from src.ai.tokens import record_usage

    temperature = self.temperature if temperature is None else temperature
    max_tokens = self.max_tokens if max_tokens is None else max_tokens

    kwargs = {
        "model": self.model,
        "instructions": system,
        "input": user,
        "max_output_tokens": max_tokens,
    }
    if getattr(self, "_supports_temperature", True):
        kwargs["temperature"] = temperature

    try:
        response = await self.client.responses.create(**kwargs)
    except Exception as exc:
        if "temperature" in kwargs and _temperature_unsupported(str(exc)):
            self._supports_temperature = False
            kwargs.pop("temperature", None)
            response = await self.client.responses.create(**kwargs)
        else:
            raise

    usage = getattr(response, "usage", None)
    if usage is not None:
        record_usage(
            self.provider,
            input_tokens=getattr(usage, "input_tokens", 0) or 0,
            output_tokens=getattr(usage, "output_tokens", 0) or 0,
        )
    return _extract_text(response)


def install() -> None:
    if not enabled():
        return

    from src.ai.client import OpenAIClient

    if getattr(OpenAIClient, "_responses_installed", False):
        return

    original_complete = OpenAIClient.complete

    async def complete(self, system, user, temperature=None, max_tokens=None):
        if _should_use_responses(self.config, self):
            return await _complete_responses(self, system, user, temperature, max_tokens)
        try:
            return await original_complete(self, system, user, temperature, max_tokens)
        except Exception as exc:
            if _responses_required(exc):
                self._responses_forced = True
                return await _complete_responses(self, system, user, temperature, max_tokens)
            raise

    OpenAIClient.complete = complete
    OpenAIClient._responses_installed = True
