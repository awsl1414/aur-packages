"""把 updater 的配置转成共享告警库的渠道配置。

配置解析留在本模块：config.py 不依赖 aur-notify，保持配置层只看自己的数据结构；
渠道类型与字段由共享库在构造时校验。
"""

from aur_auto_update.config import NotificationsSettings
from aur_notify import (
    ChannelConfig,
    Notifier,
    build_configured_notifier,
)


def build_notifier(settings: NotificationsSettings) -> Notifier:
    """按配置构造告警投递器；不可用时 ``enabled`` 为假，原因见 ``disabled_reason``。

    更新工具是一次性运行，节流对它没有意义，故固定关闭。
    """
    return build_configured_notifier(
        settings.enabled,
        [ChannelConfig(type=item.type, options=item.options) for item in settings.channels],
    )
