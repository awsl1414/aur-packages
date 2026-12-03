"""Bark 渠道：``POST {server}/push`` 投递 iOS 推送。

``server`` 可配置以支持自建实例；不配置时用官方服务地址。
"""

import logging
from collections.abc import Mapping
from typing import Any

import httpx

from aur_notify.channels import register
from aur_notify.models import Alert

logger = logging.getLogger(__name__)

DEFAULT_SERVER = "https://api.day.app"


class BarkChannel:
    """通过 Bark 推送告警。"""

    name = "bark"

    def __init__(
        self,
        *,
        device_key: str,
        server: str = DEFAULT_SERVER,
        group: str | None = None,
        ttl: int | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._device_key = device_key
        self._url = f"{server.rstrip('/')}/push"
        self._group = group
        self._ttl = ttl
        self._timeout = timeout

    def _payload(self, alert: Alert) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "device_key": self._device_key,
            "title": alert.title,
            "body": alert.body,
        }
        if self._group:
            payload["group"] = self._group
        if self._ttl is not None:
            payload["ttl"] = self._ttl
        return payload

    async def send(self, alert: Alert) -> None:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(self._url, json=self._payload(alert))
        # Bark 用 200 表达成功；其余状态交给上层统一记录失败
        response.raise_for_status()


def _factory(options: Mapping[str, Any]) -> BarkChannel | None:
    """构造渠道；配置错误返回 None 并记日志，不让异常穿出。"""
    device_key = str(options.get("device_key") or options.get("device-key") or "").strip()
    if not device_key:
        return None
    ttl_value = options.get("ttl")
    try:
        ttl = int(ttl_value) if ttl_value not in (None, "") else None
        timeout = float(options.get("timeout") or 10.0)
    except (TypeError, ValueError):
        logger.warning("bark 渠道的 ttl/timeout 不是合法数字，已跳过该渠道")
        return None
    return BarkChannel(
        device_key=device_key,
        server=str(options.get("server") or DEFAULT_SERVER),
        group=str(options["group"]) if options.get("group") else None,
        ttl=ttl,
        timeout=timeout,
    )


register("bark", _factory)
