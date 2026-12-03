"""把 updater 的配置转成共享告警库的渠道配置。

配置解析留在本模块：config.py 不依赖 aur-notify，保持配置层只看自己的数据结构；
渠道类型与字段由共享库在构造时校验。
"""

from aur_auto_update.config import NotificationsSettings
from aur_notify import (
    ChannelConfig,
    Notifier,
    build_channels,
    channels_from_env,
    env_enabled,
)
from aur_notify import build_notifier as _build_notifier


def build_notifier(settings: NotificationsSettings) -> Notifier:
    """按配置构造告警投递器；未启用或无渠道时返回空投递器（``enabled`` 为假）。

    更新工具是一次性运行，节流对它没有意义，故固定关闭。
    """
    # 环境变量可整段覆盖：CI 不必改仓库内配置文件即可开告警
    enabled = env_enabled()
    if enabled is None:
        enabled = settings.enabled
    if not enabled:
        return _build_notifier([])
    env_channels = channels_from_env()
    if env_channels is not None:
        return _build_notifier(build_channels(env_channels))
    channels = build_channels(
        [ChannelConfig(type=item.type, options=item.options) for item in settings.channels]
    )
    return _build_notifier(channels)
