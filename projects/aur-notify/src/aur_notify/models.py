"""告警消息与渠道配置的中立数据结构。

两个应用的配置栈不同（YAML+pydantic / TOML+dataclass），但它们都转换成这里的
结构再交给共享库，共享库因此不依赖任何一方的配置框架。
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Alert:
    """一条待投递的告警。

    ``source`` 标识告警来源（如包名或应用名），节流按它与 ``body`` 的指纹去重；
    ``title`` / ``body`` 是各渠道共用的展示内容。
    """

    source: str
    title: str
    body: str
    level: str = "error"


@dataclass(frozen=True)
class ChannelConfig:
    """一个渠道实例的配置：``type`` 决定由哪个工厂构造，``options`` 为渠道字段。"""

    type: str
    options: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DeliveryResult:
    """单个渠道的投递结果；失败只记录，不向上抛。"""

    channel: str
    ok: bool
    error: str | None = None
