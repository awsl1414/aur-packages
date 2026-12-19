"""config_migrator 迁移与清理逻辑测试"""

from typing import Any

import pytest

from aur_metadata.config import PackageConfig
from aur_metadata.models import Package, PackageVersion
from aur_metadata.services.config_migrator import (
    format_report,
    migrate_packages_config,
)


def _cfg(name: str, **overrides: Any) -> PackageConfig:
    defaults: dict[str, Any] = {
        "name": name,
        "parser_type": "qq",
        "fetch_url": "https://example.com/config.json",
        "archs": ["x86_64"],
        "parser_config": {},
        "enabled": True,
        "interval_seconds": 3600,
        "cron_expr": None,
        "description": None,
    }
    defaults.update(overrides)
    return PackageConfig(**defaults)


async def test_migrate_creates_updates_and_soft_disables_orphan(
    db: None, make_package: Any
) -> None:
    managed = await make_package(
        name="kept", fetch_url="https://old.example.com", enabled=False
    )
    orphan = await make_package(name="legacy", enabled=True)
    await PackageVersion.create(
        package=orphan, version="1.0.0", urls="{}", status="success"
    )

    report = await migrate_packages_config(
        [_cfg("new"), _cfg("kept", fetch_url="https://new.example.com")]
    )

    assert report.created == ["new"]
    assert report.updated == ["kept"]
    assert report.disabled == ["legacy"]
    assert report.pruned == []
    assert report.orphans == ["legacy"]
    assert report.dry_run is False

    # 托管包保留运行期 enabled 状态
    await managed.refresh_from_db()
    assert managed.fetch_url == "https://new.example.com"
    assert managed.enabled is False

    # 孤儿包被软禁用且保留历史快照
    await orphan.refresh_from_db()
    assert orphan.enabled is False
    assert await PackageVersion.filter(package=orphan).count() == 1


async def test_migrate_idempotent_on_already_disabled_orphan(
    db: None, make_package: Any
) -> None:
    await make_package(name="legacy", enabled=False)

    report = await migrate_packages_config([_cfg("a")])

    assert report.disabled == []
    assert report.pruned == []
    assert report.orphans == ["legacy"]


async def test_migrate_dry_run_does_not_write_db(
    db: None, make_package: Any
) -> None:
    managed = await make_package(name="kept", fetch_url="https://old.example.com")
    orphan = await make_package(name="legacy", enabled=True)

    report = await migrate_packages_config(
        [_cfg("new"), _cfg("kept", fetch_url="https://new.example.com")],
        dry_run=True,
    )

    assert report.dry_run is True
    assert report.created == ["new"]
    assert report.updated == ["kept"]
    assert report.disabled == ["legacy"]
    assert report.orphans == ["legacy"]
    assert "[dry-run]" in format_report(report)

    assert await Package.filter(name="new").exists() is False
    await managed.refresh_from_db()
    assert managed.fetch_url == "https://old.example.com"
    await orphan.refresh_from_db()
    assert orphan.enabled is True


async def test_migrate_prune_deletes_orphan_and_cascades_history(
    db: None, make_package: Any
) -> None:
    orphan = await make_package(name="legacy", enabled=False)
    await PackageVersion.create(
        package=orphan, version="1.0.0", urls="{}", status="success"
    )

    report = await migrate_packages_config([_cfg("a")], prune=True)

    assert report.pruned == ["legacy"]
    assert report.disabled == []
    assert report.orphans == ["legacy"]
    assert await Package.filter(name="legacy").exists() is False
    assert await PackageVersion.filter(package_id=orphan.id).count() == 0


async def test_migrate_dry_run_with_prune_keeps_orphan(
    db: None, make_package: Any
) -> None:
    orphan = await make_package(name="legacy", enabled=True)
    await PackageVersion.create(
        package=orphan, version="1.0.0", urls="{}", status="success"
    )

    report = await migrate_packages_config([_cfg("a")], prune=True, dry_run=True)

    assert report.pruned == ["legacy"]
    assert report.disabled == []
    assert report.dry_run is True
    assert await Package.filter(name="legacy").exists() is True
    assert await PackageVersion.filter(package=orphan).count() == 1


async def test_migrate_validates_before_writing(
    db: None, make_package: Any
) -> None:
    orphan = await make_package(name="legacy", enabled=True)

    with pytest.raises(ValueError, match="非法 archs"):
        await migrate_packages_config([_cfg("bad", archs=["riscv"])])

    await orphan.refresh_from_db()
    assert orphan.enabled is True
    assert await Package.filter(name="bad").exists() is False


async def test_migrate_readds_soft_disabled_orphan_keeping_enabled(
    db: None, make_package: Any
) -> None:
    await make_package(name="legacy", enabled=False, fetch_url="https://old")

    report = await migrate_packages_config([_cfg("legacy")])

    assert report.updated == ["legacy"]
    assert report.orphans == []
    pkg = await Package.get(name="legacy")
    assert pkg.enabled is False
    assert pkg.fetch_url == "https://example.com/config.json"


async def test_migrate_rejects_duplicate_names(
    db: None, make_package: Any
) -> None:
    orphan = await make_package(name="legacy", enabled=True)

    with pytest.raises(ValueError, match="重名"):
        await migrate_packages_config([_cfg("dup"), _cfg("dup")], prune=True)

    await orphan.refresh_from_db()
    assert orphan.enabled is True
    assert await Package.filter(name="dup").exists() is False


def test_cli_migrate_end_to_end(tmp_path: Any, capsys: pytest.CaptureFixture[str]) -> None:
    """CLI `_migrate` 端到端验证：dry-run → 软禁用 → prune 硬删除。"""
    from aur_metadata.cli import _migrate
    from tests.fakes import make_app_config

    db_path = tmp_path / "migrate.db"
    base_cfg = make_app_config()
    cfg = base_cfg.__class__(
        server=base_cfg.server,
        http=base_cfg.http,
        qq=base_cfg.qq,
        database=base_cfg.database.__class__(sqlite_path=db_path),
        scheduler=base_cfg.scheduler,
        github=base_cfg.github,
        notifications=base_cfg.notifications,
    )

    assert _migrate(cfg, [_cfg("a"), _cfg("b")], prune=False, dry_run=False) == 0
    assert "新增 2 个" in capsys.readouterr().out

    assert _migrate(cfg, [_cfg("a")], prune=False, dry_run=True) == 0
    assert "[dry-run]" in capsys.readouterr().out

    assert _migrate(cfg, [_cfg("a")], prune=False, dry_run=False) == 0
    assert "禁用孤儿 1 个['b']" in capsys.readouterr().out

    assert _migrate(cfg, [_cfg("a")], prune=True, dry_run=False) == 0
    assert "删除孤儿 1 个['b']" in capsys.readouterr().out

