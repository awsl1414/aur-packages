"""渠道抽象：协议、注册表与构造。

新增渠道 = 在渠道模块里实现 ``Channel`` 并调用 ``register``，使用方无需改动。
配置里的 ``type`` 是注册键，不是 Python 导入路径——配置不得成为代码执行入口。
"""

import logging
import os
from collections.abc import Callable, Mapping
from typing import Any, Protocol, runtime_checkable

from aur_notify.models import Alert, ChannelConfig

logger = logging.getLogger(__name__)

# 凭证等敏感字段的覆盖前缀：AUR_NOTIFY_<TYPE>_<FIELD>
_ENV_PREFIX = "AUR_NOTIFY_"


def env_var_name(channel_type: str, field_name: str) -> str:
    """渠道选项字段对应的环境变量名（``device-key`` 与 ``device_key`` 归一化）"""
    normalized_field = field_name.upper().replace("-", "_")
    return f"{_ENV_PREFIX}{channel_type.upper()}_{normalized_field}"


@runtime_checkable
class Channel(Protocol):
    """一个渠道实例：``name`` 用于日志与结果，``send`` 投递一条告警。"""

    name: str

    async def send(self, alert: Alert) -> None: ...


# 工厂把选项字典转成渠道实例；缺必填字段等构造失败时返回 None，
# 由 build_channels 统一记录警告并跳过该实例。
ChannelFactory = Callable[[Mapping[str, Any]], Channel | None]

_REGISTRY: dict[str, ChannelFactory] = {}


def register(channel_type: str, factory: ChannelFactory) -> None:
    """登记渠道类型；重复登记覆盖旧工厂（便于测试替换）"""
    _REGISTRY[channel_type.lower()] = factory


def registered_types() -> set[str]:
    """已登记的渠道类型集合"""
    return set(_REGISTRY)


def apply_env_overrides(
    channel_type: str,
    options: Mapping[str, Any],
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """用环境变量覆盖渠道选项：env 优先于配置，仅在 env 非空时生效。

    只覆盖配置里已经出现的键——env 不能凭空引入一个渠道字段，否则一个残留
    变量就会让渠道在缺少其余配置时被误判为可用。
    """
    resolved: dict[str, Any] = dict(options)
    source = os.environ if environ is None else environ
    for key in options:
        value = source.get(env_var_name(channel_type, key))
        if value:
            resolved[key] = value
    return resolved


def build_channels(configs: list[ChannelConfig]) -> list[Channel]:
    """按配置构造渠道实例；未知类型或构造失败的类型跳过并记录警告。

    渠道按配置顺序返回，``Notifier`` 并发投递，顺序只影响日志可读性。
    """
    channels: list[Channel] = []
    for config in configs:
        channel_type = config.type.lower()
        factory = _REGISTRY.get(channel_type)
        if factory is None:
            logger.warning(
                "未知的告警渠道类型 %r，已跳过（可用类型: %s）",
                config.type,
                ", ".join(sorted(_REGISTRY)),
            )
            continue
        options = apply_env_overrides(channel_type, config.options)
        channel = factory(options)
        if channel is None:
            logger.warning("告警渠道 %r 配置不完整，已跳过", config.type)
            continue
        channels.append(channel)
    return channels
