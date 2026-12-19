"""包配置迁移与清理模块：将 SQLite ``packages`` 表同步到最新 ``packages.toml``。

与 ``package_seeder.sync_packages_from_config`` 复用校验与字段投影逻辑，
补齐孤儿包（已从 ``packages.toml`` 移除但仍在库中）的迁移策略：
- 默认软禁用（``enabled = False``）：保留 ``package_versions`` 采集历史，可逆；
- 显式 ``prune=True`` 时硬删除：经 ``ON DELETE CASCADE`` 连带清掉历史快照；
- ``dry_run=True`` 仅计算并输出计划，不写入数据库。

托管包的 ``enabled`` 仍保持 DB 现值，避免覆盖运行期运维启停状态。
"""

import logging
from dataclasses import dataclass
from typing import Any

from tortoise.transactions import in_transaction

from aur_metadata.config import PackageConfig
from aur_metadata.models import Package
from aur_metadata.services.package_seeder import _definition_fields, _validate

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MigrationReport:
    """一次配置迁移与清理的结果摘要。"""

    created: list[str]
    updated: list[str]
    disabled: list[str]
    pruned: list[str]
    orphans: list[str]
    dry_run: bool = False


def format_report(report: MigrationReport) -> str:
    prefix = "[dry-run] " if report.dry_run else ""
    return (
        f"{prefix}配置迁移完成："
        f"新增 {len(report.created)} 个{report.created}，"
        f"更新 {len(report.updated)} 个{report.updated}，"
        f"禁用孤儿 {len(report.disabled)} 个{report.disabled}，"
        f"删除孤儿 {len(report.pruned)} 个{report.pruned}，"
        f"全部孤儿 {len(report.orphans)} 个{report.orphans}"
    )


def _index_configs(packages: list[PackageConfig]) -> dict[str, PackageConfig]:
    """按 name 建索引，显式拦截重名条目（避免字典推导静默覆盖引发误删）。"""
    config_by_name: dict[str, PackageConfig] = {}
    duplicates: list[str] = []
    for cfg in packages:
        if cfg.name in config_by_name:
            duplicates.append(cfg.name)
            continue
        config_by_name[cfg.name] = cfg
    if duplicates:
        raise ValueError(f"包配置存在重名条目：{sorted(set(duplicates))}")
    return config_by_name


async def _run_migration(
    config_by_name: dict[str, PackageConfig],
    *,
    prune: bool,
    dry_run: bool,
) -> MigrationReport:
    existing_by_name: dict[str, Package] = {
        pkg.name: pkg for pkg in await Package.all()
    }

    created: list[str] = []
    to_create: list[tuple[PackageConfig, dict[str, Any]]] = []
    updated: list[str] = []
    to_update: list[tuple[Package, dict[str, Any]]] = []

    for name, cfg in config_by_name.items():
        fields: dict[str, Any] = _definition_fields(cfg)
        existing: Package | None = existing_by_name.get(name)
        if existing is None:
            created.append(name)
            to_create.append((cfg, fields))
            continue
        changed_fields: dict[str, Any] = {
            key: value for key, value in fields.items() if getattr(existing, key) != value
        }
        if changed_fields:
            updated.append(name)
            to_update.append((existing, changed_fields))

    orphan_names: list[str] = sorted(
        set(existing_by_name) - set(config_by_name)
    )
    to_disable: list[Package] = []
    disabled: list[str] = []
    pruned: list[str] = []

    if prune:
        pruned = list(orphan_names)
    else:
        for name in orphan_names:
            pkg = existing_by_name[name]
            if pkg.enabled:
                to_disable.append(pkg)
                disabled.append(name)

    if not dry_run:
        for cfg, fields in to_create:
            await Package.create(name=cfg.name, enabled=cfg.enabled, **fields)
        for existing, changed_fields in to_update:
            for key, value in changed_fields.items():
                setattr(existing, key, value)
            await existing.save()
        if prune and pruned:
            await Package.filter(name__in=pruned).delete()
        elif to_disable:
            for pkg in to_disable:
                pkg.enabled = False
                await pkg.save()

    return MigrationReport(
        created=created,
        updated=updated,
        disabled=disabled,
        pruned=pruned,
        orphans=orphan_names,
        dry_run=dry_run,
    )


async def migrate_packages_config(
    packages: list[PackageConfig],
    *,
    prune: bool = False,
    dry_run: bool = False,
) -> MigrationReport:
    """将 ``packages`` 表对齐到最新 ``packages.toml`` 配置。

    写库路径的读取与写入包在单事务内执行，任一步失败整体回滚；无变化的行
    跳过写入，避免幂等重跑污染 ``updated_at``。
    """
    _validate(packages)
    config_by_name: dict[str, PackageConfig] = _index_configs(packages)

    if dry_run:
        report = await _run_migration(config_by_name, prune=prune, dry_run=True)
    else:
        async with in_transaction():
            report = await _run_migration(config_by_name, prune=prune, dry_run=False)

    if report.disabled:
        verb = "将禁用" if dry_run else "已禁用"
        logger.warning(
            "以下包不在 packages.toml 中，%s（保留历史快照；确认删除请执行 "
            "aur-metadata migrate --prune）：%s",
            verb,
            report.disabled,
        )
    if report.pruned:
        verb = "将删除" if dry_run else "已删除"
        logger.warning("以下孤儿包%s（含采集历史）：%s", verb, report.pruned)

    logger.info(format_report(report))
    return report
