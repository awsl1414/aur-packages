"""把 metadata 的告警配置组装成共享告警库的投递器。

配置解析留在 config.py，本模块只做「配置 → notifier」与「失败 → Alert」两件事，
使 PackageService 不依赖 aur-notify 的具体类型。
"""

import asyncio
import logging
from typing import Any, Protocol

from aur_metadata.config import NotificationsConfig
from aur_notify import (
    Alert,
    ChannelConfig,
    Notifier,
    build_channels,
    channels_from_env,
    env_enabled,
)
from aur_notify import build_notifier as _build_notifier

logger = logging.getLogger(__name__)


class NotifierLike(Protocol):
    """投递器的最小契约：``enabled`` 与 ``notify``。

    只依赖协议而非 ``aur_notify.Notifier``，测试可以用一行假对象替换，
    不必构造完整渠道链。
    """

    @property
    def enabled(self) -> bool: ...

    async def notify(self, alert: Alert) -> Any: ...


def build_notifier(config: NotificationsConfig) -> Notifier:
    """按配置构造投递器；关闭或无渠道时返回空投递器（``enabled`` 为假）。"""
    # 环境变量可整段覆盖：部署侧不必改配置文件即可开告警
    enabled = env_enabled()
    if enabled is None:
        enabled = config.enabled
    if not enabled:
        return _build_notifier([])
    env_channels = channels_from_env()
    if env_channels is not None:
        return _build_notifier(
            build_channels(env_channels), cooldown_seconds=config.cooldown_seconds
        )
    channels = build_channels(
        [ChannelConfig(type=item.type, options=item.options) for item in config.channels]
    )
    return _build_notifier(channels, cooldown_seconds=config.cooldown_seconds)


class FailureAlertDispatcher:
    """把 (包名, 错误) 变成 Alert 并异步投递。

    ``notify`` 是 async 的：采集路径 ``await`` 它时只在后台起任务，不等待渠道
    完成，避免 SMTP 之类慢渠道拖慢采集。在途任务持有引用防止被 GC。
    """

    def __init__(self, notifier: NotifierLike) -> None:
        self._notifier = notifier
        self._tasks: set[asyncio.Task[None]] = set()

    @property
    def enabled(self) -> bool:
        return self._notifier.enabled

    async def notify(self, package_name: str, error: str) -> None:
        """上游调用方 ``await`` 本方法；它只负责排队，立即返回。"""
        if not self._notifier.enabled:
            return
        task = asyncio.create_task(self._deliver(package_name, error))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _deliver(self, package_name: str, error: str) -> None:
        alert = Alert(
            source=package_name,
            title=f"aur-metadata: {package_name} 采集失败",
            body=error,
        )
        try:
            await self._notifier.notify(alert)
        except Exception:
            logger.exception("投递 %s 的采集失败告警时异常", package_name)

    async def aclose(self) -> None:
        """等待在途投递结束（进程退出前调用，尽力而为）。"""
        if not self._tasks:
            return
        await asyncio.gather(*self._tasks, return_exceptions=True)
