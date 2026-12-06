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
    build_configured_notifier,
)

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
    """按配置构造投递器；关闭、无渠道或构造出错时返回不可用的投递器（``enabled`` 为假）。"""
    return build_configured_notifier(
        config.enabled,
        [ChannelConfig(type=item.type, options=item.options) for item in config.channels],
        cooldown_seconds=config.cooldown_seconds,
    )


def log_notifier_status(notifier: Notifier) -> None:
    """启动时给出告警可用性结论，排查「收不到告警」先看这一行。"""
    if notifier.enabled:
        logger.info("失败告警已启用，可用渠道: %s", ", ".join(notifier.channel_names))
    elif notifier.misconfigured:
        logger.warning("失败告警不可用：%s。采集失败将跳过告警", notifier.disabled_reason)
    else:
        logger.info("失败告警未生效：%s。采集失败将仅记录日志", notifier.disabled_reason)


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
