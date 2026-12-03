"""渠道注册表与环境变量覆盖。"""

from collections.abc import Mapping
from typing import Any

from aur_notify import ChannelConfig, build_channels, register
from aur_notify.channels import (
    Channel,
    apply_env_overrides,
    env_var_name,
    registered_types,
)


class _Recorder:
    """测试用渠道：记录收到的告警"""

    def __init__(self, name: str, options: Mapping[str, Any]) -> None:
        self.name = name
        self.options = options
        self.received: list[Any] = []

    async def send(self, alert: Any) -> None:
        self.received.append(alert)


def _register_recorder(channel_type: str, name: str) -> None:
    def factory(options: Mapping[str, Any]) -> Channel | None:
        return _Recorder(name, options)

    register(channel_type, factory)


def test_builtin_channels_registered() -> None:
    assert {"email", "bark"} <= registered_types()


def test_build_channels_dispatch_by_type() -> None:
    _register_recorder("rec-a", "a")
    _register_recorder("rec-b", "b")

    channels = build_channels(
        [ChannelConfig(type="rec-a", options={}), ChannelConfig(type="rec-b", options={})]
    )

    assert [c.name for c in channels] == ["a", "b"]


def test_unknown_type_is_skipped() -> None:
    _register_recorder("known", "known")

    channels = build_channels(
        [ChannelConfig(type="known", options={}), ChannelConfig(type="nope", options={})]
    )

    assert [c.name for c in channels] == ["known"]


def test_factory_returning_none_is_skipped() -> None:
    def factory(_options: Mapping[str, Any]) -> Channel | None:
        return None

    register("broken", factory)

    assert build_channels([ChannelConfig(type="broken", options={})]) == []


def test_env_var_name_normalizes_dashes() -> None:
    assert env_var_name("bark", "device_key") == "AUR_NOTIFY_BARK_DEVICE_KEY"
    assert env_var_name("bark", "device-key") == "AUR_NOTIFY_BARK_DEVICE_KEY"


def test_env_override_precedence() -> None:
    resolved = apply_env_overrides(
        "email",
        {"password": "from-config", "host": "smtp.example"},
        {"AUR_NOTIFY_EMAIL_PASSWORD": "from-env"},
    )

    assert resolved["password"] == "from-env"
    assert resolved["host"] == "smtp.example"


def test_env_override_does_not_introduce_new_keys() -> None:
    resolved = apply_env_overrides(
        "bark", {"device_key": ""}, {"AUR_NOTIFY_BARK_SERVER": "https://self.host"}
    )

    assert "server" not in resolved


def test_empty_env_does_not_override() -> None:
    resolved = apply_env_overrides(
        "email", {"password": "configured"}, {"AUR_NOTIFY_EMAIL_PASSWORD": ""}
    )

    assert resolved["password"] == "configured"
