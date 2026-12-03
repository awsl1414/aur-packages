"""告警投递编排：节流、并发投递与失败隔离。

投递始终是尽力而为：任何渠道的异常都只记录，不向调用方抛出，避免告警本身
影响应用的主流程判定。
"""

import asyncio
import hashlib
import logging
import time
from collections.abc import Callable

from aur_notify.channels import Channel
from aur_notify.models import Alert, DeliveryResult

logger = logging.getLogger(__name__)

# 单轮投递的总超时：SMTP 与网络渠道都可能挂住，主流程不能等它们
_DELIVERY_TIMEOUT_SECONDS = 10.0


def _fingerprint(alert: Alert) -> str:
    """错误特征取正文哈希：同一包换了一种错误不应被当成同一条抑制掉"""
    digest = hashlib.sha256(alert.body.encode("utf-8")).hexdigest()
    return digest[:16]


class Notifier:
    """按渠道投递告警，可选按 (来源, 错误特征) 节流。

    节流状态是进程内内存，重启清空——常驻服务单实例足够，不需要持久化。
    """

    def __init__(
        self,
        channels: list[Channel],
        *,
        cooldown_seconds: float = 0.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._channels = channels
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._last_sent: dict[tuple[str, str], float] = {}

    @property
    def channel_names(self) -> list[str]:
        return [channel.name for channel in self._channels]

    @property
    def enabled(self) -> bool:
        return bool(self._channels)

    def _key(self, alert: Alert) -> tuple[str, str]:
        return (alert.source, _fingerprint(alert))

    def _should_send(self, alert: Alert, now: float) -> bool:
        if self._cooldown <= 0:
            return True
        last = self._last_sent.get(self._key(alert))
        return last is None or now - last >= self._cooldown

    async def notify(self, alert: Alert) -> list[DeliveryResult]:
        """投递一条告警；无渠道或被节流时返回空列表。

        返回各渠道的结果仅供调用方记录，调用方不应据此改变主流程判定。
        """
        if not self._channels:
            return []
        now = self._clock()
        if not self._should_send(alert, now):
            logger.info(
                "告警已抑制（冷却窗口内重复）：source=%s", alert.source
            )
            return []

        settled: dict[str, DeliveryResult] = {}

        async def _deliver(channel: Channel) -> DeliveryResult:
            try:
                await channel.send(alert)
            except Exception as exc:  # noqa: BLE001 - 渠道异常必须被隔离，不能让告警拖垮主流程
                logger.warning(
                    "告警渠道 %s 投递失败：%s", channel.name, exc
                )
                result = DeliveryResult(channel=channel.name, ok=False, error=str(exc))
            else:
                result = DeliveryResult(channel=channel.name, ok=True)
            settled[channel.name] = result
            return result

        try:
            async with asyncio.timeout(_DELIVERY_TIMEOUT_SECONDS):
                results = list(
                    await asyncio.gather(*(_deliver(ch) for ch in self._channels))
                )
        except TimeoutError:
            logger.warning("告警投递超时（%.0fs），已放弃", _DELIVERY_TIMEOUT_SECONDS)
            # 超时前已完成的渠道保留真实结果；其余标 timeout
            return [
                settled.get(ch.name)
                or DeliveryResult(channel=ch.name, ok=False, error="timeout")
                for ch in self._channels
            ]
        # 至少有一个渠道成功才占用冷却窗口：全部失败时下次仍应重试
        if self._cooldown > 0 and any(r.ok for r in results):
            self._last_sent[self._key(alert)] = now
        return results


def build_notifier(
    channels: list[Channel], *, cooldown_seconds: float = 0.0
) -> Notifier:
    """构造投递器；渠道列表来自 ``build_channels`` 的配置解析结果"""
    return Notifier(channels, cooldown_seconds=cooldown_seconds)
