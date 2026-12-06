"""metadata 侧的告警接入：配置解析、失败出口与投递。"""

import logging
from pathlib import Path
from typing import Any, cast

import pytest

from aur_metadata.config import NotificationChannelConfig, NotificationsConfig, load_config
from aur_metadata.fetcher import Fetcher
from aur_metadata.models import Package
from aur_metadata.registry import PackageRegistry
from aur_metadata.services.notifications import (
    FailureAlertDispatcher,
    NotifierLike,
    build_notifier,
    log_notifier_status,
)
from aur_metadata.services.package_service import PackageService


class _Recorder:
    def __init__(self) -> None:
        self.alerts: list[Any] = []

    async def send(self, alert: Any) -> None:
        self.alerts.append(alert)


class _EmptyNotifier:
    enabled = False

    async def notify(self, _alert: Any) -> list[Any]:
        return []


def _write_config(tmp_path: Path, extra: str = "") -> Path:
    body = f"""
[server]
host = "127.0.0.1"
port = 8000

[http]
user_agent = "ua"
default_timeout = 5.0
chunk_size = 1024
log_body_max_length = 100
retry_max_attempts = 1
retry_backoff_seconds = 0.0

[qq]
origin = "https://im.qq.com"
cookie_url = "https://im.qq.com/index/"
sign_url = "https://im.qq.com/sign"
oidb_command = "0x1"
oidb_service_type = 1

[database]
sqlite_path = "test.db"

[github]
token = ""

[scheduler]
enabled = false
timezone = "Asia/Shanghai"
jitter_seconds = 0
min_collect_interval_seconds = 0
run_on_startup = false
{extra}
"""
    path = tmp_path / "config.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_notifications_absent_disables_alerts(tmp_path: Path) -> None:
    config = load_config(_write_config(tmp_path))

    assert config.notifications.enabled is False
    assert config.notifications.channels == ()
    assert build_notifier(config.notifications).enabled is False


def test_notifications_parsed(tmp_path: Path) -> None:
    config = load_config(
        _write_config(
            tmp_path,
            """
[notifications]
enabled = true
cooldown_seconds = 60

[[notifications.channels]]
type = "bark"

[notifications.channels.options]
device_key = "k"
""",
        )
    )

    assert config.notifications.enabled is True
    assert config.notifications.cooldown_seconds == 60
    assert config.notifications.channels[0].type == "bark"


async def test_dispatcher_queues_and_delivers() -> None:
    recorder = _Recorder()

    class Notifier:
        enabled = True

        async def notify(self, alert: Any) -> list[Any]:
            await recorder.send(alert)
            return []

    dispatcher = FailureAlertDispatcher(cast(NotifierLike, Notifier()))
    await dispatcher.notify("qq", "boom")
    await dispatcher.aclose()

    assert len(recorder.alerts) == 1
    assert recorder.alerts[0].source == "qq"
    assert "采集失败" in recorder.alerts[0].title


async def test_dispatcher_is_noop_when_disabled() -> None:
    dispatcher = FailureAlertDispatcher(cast(NotifierLike, _EmptyNotifier()))

    await dispatcher.notify("qq", "boom")
    await dispatcher.aclose()


async def test_dispatcher_swallows_notifier_errors() -> None:
    class Boom:
        enabled = True

        async def notify(self, _alert: Any) -> list[Any]:
            raise RuntimeError("channel down")

    dispatcher = FailureAlertDispatcher(cast(NotifierLike, Boom()))
    await dispatcher.notify("qq", "boom")
    await dispatcher.aclose()


async def test_failure_alert_callback_invoked_on_audit_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """persist_version_failure 落库后把错误交给回调"""
    from aur_metadata.services.package_service import PackageService

    received: list[tuple[str, str]] = []

    async def _alert(name: str, error: str) -> None:
        received.append((name, error))

    class _Pkg:  # 只需 name 属性；真实 Package 依赖 DB
        name = "demo"

    class FakeVersion:
        @staticmethod
        async def create(**_kwargs: Any) -> None:
            return None

    monkeypatch.setattr(
        "aur_metadata.services.package_service.PackageVersion", FakeVersion
    )

    service = PackageService(
        cast(Fetcher, object()),
        cast(PackageRegistry, object()),
        failure_alert=_alert,
    )
    await service.persist_version_failure(cast(Package, _Pkg()), "network down")

    assert received == [("demo", "network down")]


async def test_callback_errors_do_not_break_audit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from aur_metadata.services.package_service import PackageService

    class _Pkg:  # 只需 name 属性；真实 Package 依赖 DB
        name = "demo"

    class FakeVersion:
        created = False

        @classmethod
        async def create(cls, **_kwargs: Any) -> None:
            cls.created = True

    async def _boom(_name: str, _error: str) -> None:
        raise RuntimeError("notifier down")

    monkeypatch.setattr(
        "aur_metadata.services.package_service.PackageVersion", FakeVersion
    )

    service = PackageService(
        cast(Fetcher, object()),
        cast(PackageRegistry, object()),
        failure_alert=_boom,
    )
    await service.persist_version_failure(cast(Package, _Pkg()), "e")

    assert FakeVersion.created is True


def test_channel_config_type() -> None:
    config = NotificationsConfig(
        enabled=True,
        cooldown_seconds=0,
        channels=(NotificationChannelConfig(type="email", options={"host": "h"}),),
    )

    assert config.channels[0].options["host"] == "h"


async def test_schedule_failure_does_not_double_alert(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """定时路径：版本域失败已由 svc 告警，调度器不得再发一条"""
    from aur_metadata.services.package_service import CollectFailedError
    from aur_metadata.services.schedule_service import ScheduleService

    alerts: list[tuple[str, str]] = []

    class _Svc:
        alert_enabled = True

        async def collect_version(self, _name: str) -> None:
            raise CollectFailedError("采集 demo 版本失败")

        async def emit_failure_alert(self, name: str, error: str) -> None:
            alerts.append((name, error))

    class _Pkg:
        name = "demo"

    monkeypatch.setattr(
        "aur_metadata.services.schedule_service.Package.get",
        staticmethod(lambda **_kw: _async_return(_Pkg())),
    )

    service = ScheduleService.__new__(ScheduleService)
    service._svc = cast(PackageService, _Svc())
    with caplog.at_level(logging.WARNING, logger="aur_metadata.services.schedule_service"):
        await ScheduleService._collect_version(service, 1)  # type: ignore[arg-type]

    assert alerts == []
    assert "已触发告警" in caplog.text


async def test_schedule_failure_logs_when_alert_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """未配置可用告警渠道时，定时失败日志必须明确提示跳过告警而非『已告警』"""
    from aur_metadata.services.package_service import CollectFailedError
    from aur_metadata.services.schedule_service import ScheduleService

    class _Svc:
        alert_enabled = False

        async def collect_version(self, _name: str) -> None:
            raise CollectFailedError("采集 demo 版本失败")

        async def emit_failure_alert(self, _name: str, _error: str) -> None:
            return None

    class _Pkg:
        name = "demo"

    monkeypatch.setattr(
        "aur_metadata.services.schedule_service.Package.get",
        staticmethod(lambda **_kw: _async_return(_Pkg())),
    )

    service = ScheduleService.__new__(ScheduleService)
    service._svc = cast(PackageService, _Svc())
    schedule_logger = "aur_metadata.services.schedule_service"
    with caplog.at_level(logging.WARNING, logger=schedule_logger):
        await ScheduleService._collect_version(service, 1)  # type: ignore[arg-type]

    assert "采集 demo 版本失败（未配置可用告警渠道，跳过告警）" in caplog.text
    assert "已告警" not in caplog.text
    assert "已触发告警" not in caplog.text

    caplog.clear()

    class _CrashSvc(_Svc):
        async def collect_version(self, _name: str) -> None:
            raise RuntimeError("db error")

    service._svc = cast(PackageService, _CrashSvc())
    with caplog.at_level(logging.WARNING, logger=schedule_logger):
        await ScheduleService._collect_version(service, 1)  # type: ignore[arg-type]

    assert "采集 demo 异常（未配置可用告警渠道，跳过告警）" in caplog.text


async def test_schedule_unexpected_failure_alerts_when_configured(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """已配置渠道：意外异常必须交给告警出口，且不得误报『未配置告警渠道』"""
    from aur_metadata.services.schedule_service import ScheduleService

    emitted: list[tuple[str, str]] = []

    class _Svc:
        alert_enabled = True

        async def collect_version(self, _name: str) -> None:
            raise RuntimeError("db error")

        async def emit_failure_alert(self, name: str, error: str) -> None:
            emitted.append((name, error))

    class _Pkg:
        name = "demo"

    monkeypatch.setattr(
        "aur_metadata.services.schedule_service.Package.get",
        staticmethod(lambda **_kw: _async_return(_Pkg())),
    )

    service = ScheduleService.__new__(ScheduleService)
    service._svc = cast(PackageService, _Svc())
    with caplog.at_level(logging.WARNING, logger="aur_metadata.services.schedule_service"):
        await ScheduleService._collect_version(service, 1)  # type: ignore[arg-type]

    assert emitted == [("demo", "采集异常（见服务日志）")]
    assert "未配置可用告警渠道" not in caplog.text


def test_package_service_alert_enabled() -> None:
    def build(failure_alert: Any) -> PackageService:
        return PackageService(
            cast(Fetcher, object()), cast(PackageRegistry, object()), failure_alert=failure_alert
        )

    assert build(None).alert_enabled is False

    async def _alert(_name: str, _error: str) -> None:
        return None

    assert build(_alert).alert_enabled is True


def test_log_notifier_status_messages(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUR_NOTIFY_ENABLED", raising=False)
    monkeypatch.delenv("AUR_NOTIFY_CHANNELS", raising=False)
    status_logger = "aur_metadata.services.notifications"

    disabled = build_notifier(NotificationsConfig(enabled=False, cooldown_seconds=0, channels=()))
    with caplog.at_level(logging.INFO, logger=status_logger):
        log_notifier_status(disabled)
    assert "失败告警未生效：配置未启用告警" in caplog.text

    caplog.clear()
    unconfigured = build_notifier(NotificationsConfig(enabled=True, cooldown_seconds=0, channels=()))
    with caplog.at_level(logging.INFO, logger=status_logger):
        log_notifier_status(unconfigured)
    assert "失败告警未生效：未配置告警渠道。采集失败将仅记录日志" in caplog.text

    caplog.clear()
    broken = build_notifier(
        NotificationsConfig(
            enabled=True,
            cooldown_seconds=0,
            channels=(NotificationChannelConfig(type="bark", options={"device_key": ""}),),
        )
    )
    with caplog.at_level(logging.WARNING, logger=status_logger):
        log_notifier_status(broken)
    assert "失败告警不可用：已配置的告警渠道均不可用" in caplog.text

    caplog.clear()
    enabled = build_notifier(
        NotificationsConfig(
            enabled=True,
            cooldown_seconds=0,
            channels=(NotificationChannelConfig(type="bark", options={"device_key": "k"}),),
        )
    )
    with caplog.at_level(logging.INFO, logger=status_logger):
        log_notifier_status(enabled)
    assert "失败告警已启用，可用渠道: bark" in caplog.text


async def _async_return(value: Any) -> Any:
    return value
