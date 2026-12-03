"""metadata 侧的告警接入：配置解析、失败出口与投递。"""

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
) -> None:
    """定时路径：版本域失败已由 svc 告警，调度器不得再发一条"""
    from aur_metadata.services.package_service import CollectFailedError
    from aur_metadata.services.schedule_service import ScheduleService

    alerts: list[tuple[str, str]] = []

    class _Svc:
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
    await ScheduleService._collect_version(service, 1)  # type: ignore[arg-type]

    assert alerts == []


async def _async_return(value: Any) -> Any:
    return value
