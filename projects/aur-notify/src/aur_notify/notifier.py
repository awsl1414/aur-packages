"""告警投递编排：节流、并发投递与失败隔离。

投递始终是尽力而为：任何渠道的异常都只记录，不向调用方抛出，避免告警本身
影响应用的主流程判定。
"""

import asyncio
import hashlib
import logging
import time
from collections.abc import Callable, Sequence

from aur_notify.channels import (
    Channel,
    build_channels,
    channels_from_env,
    env_enabled,
)
from aur_notify.models import Alert, ChannelConfig, DeliveryResult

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
        disabled_reason: str | None = None,
        misconfigured: bool = False,
    ) -> None:
        self._channels = channels
        self._cooldown = cooldown_seconds
        self._clock = clock
        self._disabled_reason = disabled_reason
        self._misconfigured = misconfigured
        self._last_sent: dict[tuple[str, str], float] = {}

    @property
    def channel_names(self) -> list[str]:
        return [channel.name for channel in self._channels]

    @property
    def enabled(self) -> bool:
        return bool(self._channels)

    @property
    def disabled_reason(self) -> str | None:
        """无可用渠道时的原因说明；存在可用渠道时返回 None。"""
        if self._channels:
            return None
        return self._disabled_reason or "未配置告警渠道"

    @property
    def misconfigured(self) -> bool:
        """配置已开启并声明了渠道，但所有渠道均构造失败时为真。"""
        return not self._channels and self._misconfigured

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
            logger.info(
                "跳过告警投递：%s（source=%s）", self.disabled_reason, alert.source
            )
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
        ok_channels = [r.channel for r in results if r.ok]
        if ok_channels:
            logger.info(
                "告警已投递（source=%s，成功渠道: %s）",
                alert.source,
                ", ".join(ok_channels),
            )
            if self._cooldown > 0:
                self._last_sent[self._key(alert)] = now
        else:
            logger.warning("告警投递失败，所有渠道均未送达（source=%s）", alert.source)
        return results


def _unavailable(
    reason: str, cooldown_seconds: float, *, misconfigured: bool = False
) -> Notifier:
    return Notifier(
        [],
        cooldown_seconds=cooldown_seconds,
        disabled_reason=reason,
        misconfigured=misconfigured,
    )


def build_configured_notifier(
    enabled: bool,
    configs: Sequence[ChannelConfig],
    *,
    cooldown_seconds: float = 0.0,
) -> Notifier:
    """不可用时原因保留在 ``disabled_reason``，供调用方记录明确日志。

    本函数不抛异常：渠道构造出错同样降级为不可用，因为告警是副作用，
    不能让它阻断服务启动或更新流程。
    """
    env_flag = env_enabled()
    try:
        if env_flag is False:
            return _unavailable(
                "环境变量 AUR_NOTIFY_ENABLED 关闭了告警", cooldown_seconds
            )
        if env_flag is None and not enabled:
            return _unavailable(
                "配置未启用告警（notifications.enabled 不为 true）", cooldown_seconds
            )

        env_channels = channels_from_env()
        effective_configs = list(configs) if env_channels is None else env_channels
        if not effective_configs:
            return _unavailable("未配置告警渠道", cooldown_seconds)

        channels = build_channels(effective_configs)
        if not channels:
            return _unavailable(
                "已配置的告警渠道均不可用，请检查渠道类型、必填参数与 "
                "AUR_NOTIFY_<TYPE>_<FIELD> 凭证",
                cooldown_seconds,
                misconfigured=True,
            )
        return Notifier(channels, cooldown_seconds=cooldown_seconds)
    except Exception:
        logger.exception("构造告警渠道时异常")
        return _unavailable(
            "构造告警渠道时异常，详见上方日志",
            cooldown_seconds,
            misconfigured=True,
        )
