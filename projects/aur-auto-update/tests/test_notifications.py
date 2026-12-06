"""更新工具的失败告警接入：失败汇总与投递。"""

import logging
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

from aur_auto_update.cli import _format_failure_alert, _notify_failure
from aur_auto_update.config import ConfigLoader, PackageConfig
from aur_auto_update.services.package_updater import PackageUpdater, UpdateSummary


def _write_config(tmp_path: Path, notifications: str = "") -> Path:
    body = f"""
settings:
  api:
    base_url: "http://127.0.0.1:9/api/v1/packages"
{notifications}
packages: {{}}
"""
    path = tmp_path / "config.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_notifications_section_is_optional(tmp_path: Path) -> None:
    config = ConfigLoader.load_from_yaml(_write_config(tmp_path))

    assert config.settings.notifications.enabled is True
    assert config.settings.notifications.channels == []


def test_notifications_channels_parsed(tmp_path: Path) -> None:
    config = ConfigLoader.load_from_yaml(
        _write_config(
            tmp_path,
            """
  notifications:
    cooldown_seconds: 0
    channels:
      - type: bark
        options:
          device_key: k
          group: aur
""",
        )
    )

    channels = config.settings.notifications.channels
    assert len(channels) == 1
    assert channels[0].type == "bark"
    assert channels[0].options["device_key"] == "k"


def test_format_failure_alert_lists_packages() -> None:
    summary = UpdateSummary(
        total=3,
        succeeded=["solomd"],
        invalid=["ghost"],
        failures={"trae": "无法获取版本信息", "z-code": "下载失败"},
    )

    body = _format_failure_alert(summary)

    assert "trae: 无法获取版本信息" in body
    assert "z-code: 下载失败" in body
    assert "ghost: 不在 config.yaml 的包配置中" in body


async def test_vcs_failure_records_reason(tmp_path: Path) -> None:
    """VCS 包失败也要进 failures，告警正文才能给出包名与原因"""
    from aur_auto_update.config import VcsSourceConfig

    config_path = _write_config(tmp_path)
    updater = PackageUpdater(config_path)
    try:
        config = PackageConfig(
            name="demo-git",
            pkgbuild=str(tmp_path / "missing" / "PKGBUILD"),
            arch=["x86_64"],
            vcs=VcsSourceConfig(repo="https://example.invalid/x.git"),
        )
        recorded: list[str] = []
        ok = await updater.update_package(
            "demo-git", config, failure_sink=recorded.append
        )
        assert ok is False
        assert recorded and "VCS" in recorded[0]
    finally:
        await updater.close()


def test_failure_sink_api() -> None:
    """update_package 接受 failure_sink 并把原因回调给调用方（不依赖网络）"""
    from aur_auto_update.services.package_updater import _RunState

    state = _RunState()
    state.record("pkg", "first")
    state.record("pkg", "second")

    assert state.failures == {"pkg": "first"}


def test_failure_sink_records_reason(tmp_path: Path) -> None:
    """失败原因经 failure_sink 汇总到 UpdateSummary.failures"""
    config_path = _write_config(tmp_path)
    updater = PackageUpdater(config_path)

    async def run() -> UpdateSummary:
        try:
            return await updater.update_packages(["missing-pkg"])
        finally:
            await updater.close()

    import asyncio

    summary = asyncio.run(run())
    assert summary.invalid == ["missing-pkg"]
    assert summary.failed is True


async def test_notify_failure_swallows_notifier_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """投递器自身抛错也不能让告警改变更新结果"""

    class BoomNotifier:
        enabled = True

        async def notify(self, _alert: Any) -> None:
            raise RuntimeError("notifier down")

    config_path = _write_config(tmp_path)
    updater = PackageUpdater(config_path)
    try:
        monkeypatch.setattr(
            "aur_auto_update.cli.build_notifier", lambda _settings: BoomNotifier()
        )
        summary = UpdateSummary(total=1, failures={"p": "boom"})
        # 不抛异常即通过
        await _notify_failure(updater, summary)
    finally:
        await updater.close()


def _skip_reasons(caplog: pytest.LogCaptureFixture) -> list[tuple[str, int]]:
    """取出 ``_notify_failure`` 的跳过日志：``(原因, 日志级别)``。"""
    return [
        (record.getMessage().removeprefix("跳过失败告警："), record.levelno)
        for record in caplog.records
        if record.getMessage().startswith("跳过失败告警：")
    ]


async def test_notify_failure_noop_without_channels(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUR_NOTIFY_ENABLED", raising=False)
    monkeypatch.delenv("AUR_NOTIFY_CHANNELS", raising=False)
    config_path = _write_config(tmp_path)
    updater = PackageUpdater(config_path)
    try:
        with caplog.at_level(logging.INFO, logger="aur_auto_update.cli"):
            await _notify_failure(
                updater, UpdateSummary(total=1, failures={"p": "x"})
            )
    finally:
        await updater.close()

    assert _skip_reasons(caplog) == [("未配置告警渠道", logging.INFO)]


async def test_notify_failure_logs_misconfigured_channels(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AUR_NOTIFY_ENABLED", raising=False)
    monkeypatch.delenv("AUR_NOTIFY_CHANNELS", raising=False)
    config_path = _write_config(
        tmp_path,
        """
  notifications:
    enabled: true
    channels:
      - type: bark
        options:
          device_key: ""
""",
    )
    updater = PackageUpdater(config_path)
    try:
        with caplog.at_level(logging.INFO, logger="aur_auto_update.cli"):
            await _notify_failure(
                updater, UpdateSummary(total=1, failures={"p": "x"})
            )
    finally:
        await updater.close()

    [(reason, level)] = _skip_reasons(caplog)
    assert "均不可用" in reason
    assert level == logging.WARNING


async def _dispatch_with_summary_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    update_all: Callable[[PackageUpdater], Awaitable[UpdateSummary]],
) -> tuple[int, Path]:
    import argparse

    from aur_auto_update.cli import _dispatch

    config_path = _write_config(tmp_path)
    summary_path = tmp_path / "out" / "summary.json"
    monkeypatch.setattr(PackageUpdater, "update_all_packages", update_all)
    monkeypatch.delenv("AUR_NOTIFY_ENABLED", raising=False)
    monkeypatch.delenv("AUR_NOTIFY_CHANNELS", raising=False)
    args = argparse.Namespace(
        config=config_path, list=False, package=None, summary_file=summary_path
    )
    return await _dispatch(args), summary_path


@pytest.mark.parametrize(
    ("summary", "expected_code"),
    [
        pytest.param(
            UpdateSummary(
                total=3,
                succeeded=["solomd", "rustmusic"],
                failures={"qingjian-fcitx5-bin": "无法获取版本信息"},
            ),
            1,
            id="partial-failure",
        ),
        pytest.param(
            UpdateSummary(total=2, succeeded=["solomd", "rustmusic"]),
            0,
            id="all-succeeded",
        ),
    ],
)
async def test_cli_writes_summary_file_without_changing_exit_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    summary: UpdateSummary,
    expected_code: int,
) -> None:
    """--summary-file 只增加输出，退出码仍只由更新结果决定"""
    import json

    async def _fake_update_all(_self: PackageUpdater) -> UpdateSummary:
        return summary

    code, summary_path = await _dispatch_with_summary_file(
        tmp_path, monkeypatch, _fake_update_all
    )

    assert code == expected_code
    assert json.loads(summary_path.read_text(encoding="utf-8")) == {
        "total": summary.total,
        "succeeded": summary.succeeded,
        "invalid": summary.invalid,
        "failures": summary.failures,
    }


async def test_summary_file_absent_when_update_crashes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CI 以『汇总文件缺失』判定进程崩溃，更新中途抛错时不得留下该文件"""
    async def _crash(_self: PackageUpdater) -> UpdateSummary:
        raise RuntimeError("metadata down")

    with pytest.raises(RuntimeError, match="metadata down"):
        await _dispatch_with_summary_file(tmp_path, monkeypatch, _crash)

    assert not (tmp_path / "out" / "summary.json").exists()
