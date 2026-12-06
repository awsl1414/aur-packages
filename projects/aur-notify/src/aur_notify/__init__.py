"""故障告警的共享库。

对外入口：应用配置转换为 ``ChannelConfig`` 后交给 ``build_configured_notifier``；
导入本包即注册内置渠道（email、bark）。使用方只依赖这里的公开名字。
"""

# 导入即注册内置渠道，使用方无需感知渠道实现所在模块
import aur_notify.channels_bark as _channels_bark  # noqa: F401
import aur_notify.channels_email as _channels_email  # noqa: F401
from aur_notify.channels import (
    Channel,
    ChannelConfig,
    build_channels,
    channels_from_env,
    env_enabled,
    register,
)
from aur_notify.models import Alert, DeliveryResult
from aur_notify.notifier import Notifier, build_configured_notifier

__all__ = [
    "Alert",
    "Channel",
    "ChannelConfig",
    "DeliveryResult",
    "Notifier",
    "build_channels",
    "build_configured_notifier",
    "channels_from_env",
    "env_enabled",
    "register",
]
