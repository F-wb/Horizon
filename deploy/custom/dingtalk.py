"""DingTalk 自定义机器人加签与长消息分片（纯新增模块，不修改 Horizon 上游源码）。

Horizon 上游仅按 platform=dingtalk 识别响应错误码，不生成加签参数。
这里在进程内包装 WebhookNotifier：
1. 发请求前为钉钉 webhook 地址追加 timestamp 与 sign；
2. 每日摘要过长时按条目边界拆成多条消息（默认单条 ≤16000 字节）依次发送。
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import os
import time
from urllib.parse import quote_plus

_DEFAULT_MAX_BYTES = 16000


def sign_dingtalk_url(url: str, secret: str | None = None) -> str:
    """为钉钉机器人 webhook URL 追加加签参数；未配置密钥时原样返回。"""
    value = (secret if secret is not None else os.environ.get("DINGTALK_SECRET", "")).strip()
    if not value:
        return url
    timestamp = str(int(time.time() * 1000))
    string_to_sign = f"{timestamp}\n{value}"
    digest = hmac.new(
        value.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    sign = quote_plus(base64.b64encode(digest))
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}timestamp={timestamp}&sign={sign}"


def _split_markdown(text: str, max_bytes: int) -> list[str]:
    """按条目分隔线拆分长 Markdown，保证每段 UTF-8 字节数不超过 max_bytes。"""
    if len(text.encode("utf-8")) <= max_bytes:
        return [text]

    chunks: list[str] = []
    current = ""
    for segment in text.split("\n---\n"):
        candidate = segment if not current else f"{current}\n---\n{segment}"
        if len(candidate.encode("utf-8")) <= max_bytes:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        if len(segment.encode("utf-8")) <= max_bytes:
            current = segment
            continue
        # 单个条目本身过长时按行硬切
        for line in segment.splitlines(keepends=True):
            if len((current + line).encode("utf-8")) <= max_bytes:
                current += line
            else:
                if current:
                    chunks.append(current)
                current = line
    if current:
        chunks.append(current)
    return chunks or [text]


def install() -> None:
    """为当前进程内的 WebhookNotifier 注入钉钉加签与分片逻辑（幂等）。"""
    from src.services.webhook import WebhookNotifier

    if getattr(WebhookNotifier, "_dingtalk_sign_installed", False):
        return

    original_render = WebhookNotifier._render_request_components
    original_notify = WebhookNotifier.notify
    max_bytes = int(os.environ.get("DINGTALK_MAX_MESSAGE_BYTES", str(_DEFAULT_MAX_BYTES)))

    def _render_with_dingtalk_sign(self, variables):
        request_url, body_content, headers = original_render(self, variables)
        if self.config.platform == "dingtalk":
            request_url = sign_dingtalk_url(request_url)
        return request_url, body_content, headers

    async def _notify_with_dingtalk_chunks(self, variables, *, budget=None):
        if self.config.platform != "dingtalk" or variables.get("message_kind") != "summary":
            return await original_notify(self, variables, budget=budget)
        summary = str(variables.get("summary") or "")
        chunks = _split_markdown(summary, max_bytes)
        if len(chunks) <= 1:
            return await original_notify(self, variables, budget=budget)

        total = len(chunks)
        result = None
        for index, chunk in enumerate(chunks, start=1):
            part_vars = dict(variables)
            part_vars["summary"] = f"（{index}/{total}）\n\n{chunk}"
            result = await original_notify(self, part_vars, budget=budget)
            if not result.sent:
                return result
            if index < total:
                await asyncio.sleep(1.5)
        return result

    WebhookNotifier._render_request_components = _render_with_dingtalk_sign
    WebhookNotifier.notify = _notify_with_dingtalk_chunks
    WebhookNotifier._dingtalk_sign_installed = True
