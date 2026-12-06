"""投递编排：节流、失败隔离与超时。"""


import logging

import pytest

from aur_notify import Alert, Channel, ChannelConfig, Notifier, build_configured_notifier
from aur_notify.models import DeliveryResult


class _Collector:
    def __init__(self, name: str = "c", *, fail: bool = False) -> None:
        self.name = name
        self.fail = fail
        self.alerts: list[Alert] = []

    async def send(self, alert: Alert) -> None:
        self.alerts.append(alert)
        if self.fail:
            raise RuntimeError("boom")


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _alert(source: str = "pkg", body: str = "failed") -> Alert:
    return Alert(source=source, title="t", body=body)


async def test_no_channels_returns_empty() -> None:
    notifier = Notifier([])

    assert notifier.enabled is False
    assert notifier.disabled_reason == "未配置告警渠道"
    assert await notifier.notify(_alert()) == []


async def test_delivery_isolates_failures() -> None:
    ok = _Collector("ok")
    bad = _Collector("bad", fail=True)
    notifier = Notifier([ok, bad])

    results = await notifier.notify(_alert())

    assert len(ok.alerts) == 1
    assert {r.channel: r.ok for r in results} == {"ok": True, "bad": False}


async def test_cooldown_suppresses_repeated_alert() -> None:
    clock = _Clock()
    channel = _Collector()
    notifier = Notifier([channel], cooldown_seconds=60)
    notifier._clock = clock  # 测试注入时间源

    await notifier.notify(_alert(body="same"))
    clock.now = 30
    await notifier.notify(_alert(body="same"))
    clock.now = 61
    await notifier.notify(_alert(body="same"))

    assert len(channel.alerts) == 2


async def test_cooldown_distinguishes_source_and_body() -> None:
    clock = _Clock()
    channel = _Collector()
    notifier = Notifier([channel], cooldown_seconds=60)
    notifier._clock = clock

    await notifier.notify(_alert(source="a", body="x"))
    await notifier.notify(_alert(source="b", body="x"))
    await notifier.notify(_alert(source="a", body="different"))

    assert len(channel.alerts) == 3


async def test_no_cooldown_sends_every_time() -> None:
    channel = _Collector()
    notifier = Notifier([channel])

    await notifier.notify(_alert())
    await notifier.notify(_alert())

    assert len(channel.alerts) == 2


async def test_result_type_for_success() -> None:
    notifier = Notifier([_Collector("c")])

    results = await notifier.notify(_alert())

    assert results == [DeliveryResult(channel="c", ok=True)]


async def test_cooldown_only_starts_after_successful_delivery() -> None:
    """全部渠道失败时不得占用冷却窗口，否则一次故障会让告警静默到窗口结束"""
    clock = _Clock()

    class _Failing:
        name = "f"

        def __init__(self) -> None:
            self.calls = 0

        async def send(self, alert: Alert) -> None:
            self.calls += 1
            raise RuntimeError(f"down: {alert.source}")

    channel = _Failing()
    notifier = Notifier([channel], cooldown_seconds=60)
    notifier._clock = clock

    await notifier.notify(_alert(body="same"))
    clock.now = 1
    await notifier.notify(_alert(body="same"))

    assert channel.calls == 2


async def test_no_channels_logs_explicit_skip_reason(
    caplog: pytest.LogCaptureFixture,
) -> None:
    notifier = build_configured_notifier(False, [])
    with caplog.at_level(logging.INFO, logger="aur_notify.notifier"):
        assert await notifier.notify(_alert()) == []

    assert notifier.disabled_reason == "配置未启用告警（notifications.enabled 不为 true）"
    assert notifier.misconfigured is False
    assert "跳过告警投递：配置未启用告警" in caplog.text


def test_build_configured_notifier_distinguishes_reasons(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUR_NOTIFY_ENABLED", raising=False)
    monkeypatch.delenv("AUR_NOTIFY_CHANNELS", raising=False)

    bark = ChannelConfig(type="bark", options={"device_key": "k"})
    disabled = build_configured_notifier(False, [bark])
    assert (disabled.enabled, disabled.misconfigured) == (False, False)
    assert disabled.disabled_reason == "配置未启用告警（notifications.enabled 不为 true）"

    empty = build_configured_notifier(True, [])
    assert (empty.enabled, empty.misconfigured) == (False, False)
    assert empty.disabled_reason == "未配置告警渠道"

    broken = build_configured_notifier(True, [ChannelConfig(type="unknown-type", options={})])
    assert (broken.enabled, broken.misconfigured) == (False, True)
    assert broken.disabled_reason and "均不可用" in broken.disabled_reason

    valid = build_configured_notifier(True, [bark])
    assert (valid.enabled, valid.misconfigured, valid.disabled_reason) == (True, False, None)


def test_env_switch_overrides_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUR_NOTIFY_ENABLED", "false")
    monkeypatch.delenv("AUR_NOTIFY_CHANNELS", raising=False)

    notifier = build_configured_notifier(
        True, [ChannelConfig(type="bark", options={"device_key": "k"})]
    )

    assert notifier.enabled is False
    assert notifier.disabled_reason == "环境变量 AUR_NOTIFY_ENABLED 关闭了告警"


def test_construction_error_degrades_to_unavailable(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """构造抛出的异常不能穿出，否则告警会阻断服务启动"""

    def _boom(_configs: list[ChannelConfig]) -> list[Channel]:
        raise RuntimeError("bad option type")

    monkeypatch.delenv("AUR_NOTIFY_ENABLED", raising=False)
    monkeypatch.delenv("AUR_NOTIFY_CHANNELS", raising=False)
    monkeypatch.setattr("aur_notify.notifier.build_channels", _boom)

    with caplog.at_level(logging.WARNING, logger="aur_notify.notifier"):
        notifier = build_configured_notifier(
            True, [ChannelConfig(type="bark", options={"ttl": {}})]
        )

    assert notifier.enabled is False
    assert notifier.misconfigured is True
    assert notifier.disabled_reason and "构造告警渠道时异常" in notifier.disabled_reason
    assert "bad option type" in caplog.text


async def test_delivery_logs_summary(caplog: pytest.LogCaptureFixture) -> None:
    notifier = Notifier([_Collector("bark")])
    with caplog.at_level(logging.INFO, logger="aur_notify.notifier"):
        await notifier.notify(_alert())
    assert "告警已投递" in caplog.text
    assert "bark" in caplog.text

    caplog.clear()
    bad_notifier = Notifier([_Collector("bark", fail=True)])
    with caplog.at_level(logging.WARNING, logger="aur_notify.notifier"):
        await bad_notifier.notify(_alert())
    assert "所有渠道均未送达" in caplog.text
