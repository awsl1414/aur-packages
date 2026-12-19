"""aur-metadata 服务入口：FastAPI 应用工厂与命令行入口"""

import argparse
import asyncio
import json
import logging
import sys
import urllib.request
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import httpx
import uvicorn
from apscheduler import AsyncScheduler
from fastapi import FastAPI

from aur_metadata.api.v1.router import api_router as v1_router
from aur_metadata.config import (
    AppConfig,
    PackageConfig,
    load_config,
    load_packages,
)
from aur_metadata.db import close_db, init_db
from aur_metadata.fetcher import Fetcher
from aur_metadata.parsers.base import PackageFileVersionParser
from aur_metadata.parsers.registry import get_parser
from aur_metadata.response import register_exception_handlers
from aur_metadata.services.config_migrator import (
    format_report,
    migrate_packages_config,
)
from aur_metadata.services.notifications import (
    FailureAlertDispatcher,
    build_notifier,
    log_notifier_status,
)
from aur_metadata.services.package_service import PackageService
from aur_metadata.services.registry_loader import load_registry_from_db
from aur_metadata.services.schedule_service import ScheduleService


def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """应用生命周期：初始化 DB、同步包配置、加载注册表、启停调度器

    包配置以 DB 为运行时唯一来源——启动时先执行 schema.sql 建库，
    再把 packages.toml 的包定义 upsert 进 packages 表，最后从表加载
    构建注册表。调度器（APScheduler）与 httpx client 的生命周期均在
    yield 前后管理。运行配置（``AppConfig``）与包定义由 ``create_app``
    注入 ``app.state``。
    """
    config: AppConfig = app.state.config
    packages: list[PackageConfig] = app.state.packages

    # 1. 初始化数据库（首启执行 schema.sql 建库，不含种子数据）
    await init_db(config.database.sqlite_path)
    try:
        # 2. 迁移并同步包定义：packages.toml → packages 表（幂等 upsert + 软禁用孤儿）
        await migrate_packages_config(packages)
        # 3. 从 DB 加载包注册表与有效包列表（调度同步复用，不重复查库）
        registry, pkgs = await load_registry_from_db(config)

        # follow_redirects：GitHub release 等 CDN 会 302 到带签名的临时下载链接，
        # 不跟随则流式下载在重定向处直接失败
        notifier = build_notifier(config.notifications)
        log_notifier_status(notifier)
        dispatcher = FailureAlertDispatcher(notifier)
        app.state.alert_dispatcher = dispatcher

        async with httpx.AsyncClient(
            timeout=config.http.default_timeout, follow_redirects=True
        ) as client:
            fetcher: Fetcher = Fetcher(client, config.http, config.github)
            package_service: PackageService = PackageService(
                fetcher,
                registry,
                min_collect_interval_seconds=config.scheduler.min_collect_interval_seconds,
                failure_alert=dispatcher.notify if dispatcher.enabled else None,
            )
            app.state.package_service = package_service

            if config.scheduler.enabled:
                # scheduler 由 async with 管理生命周期（__aexit__ 自动 stop）
                async with AsyncScheduler() as scheduler:
                    schedule_service: ScheduleService = ScheduleService(
                        scheduler, package_service, config.scheduler, config
                    )
                    app.state.schedule_service = schedule_service
                    await schedule_service.start(pkgs)
                    yield
                    await schedule_service.stop()
            else:
                app.state.schedule_service = None
                yield
        # 等在途告警投递结束，避免进程退出时静默丢弃。
        # 告警渠道各自建连接，不依赖上面的 httpx client。
        await dispatcher.aclose()
    finally:
        # 覆盖配置同步/加载等早期失败路径，确保连接不随异常泄漏
        await close_db()


def _app_version() -> str:
    """从包元数据读取版本，与 pyproject.toml 单一来源；未安装时回退开发占位"""
    try:
        return version("aur-metadata")
    except PackageNotFoundError:
        return "0.0.0.dev0"


def create_app(config: AppConfig, packages: list[PackageConfig]) -> FastAPI:
    """构造 FastAPI 应用

    Args:
        config: 应用运行配置（configs/config.toml 加载）
        packages: 包采集定义（configs/packages.toml 加载）
    """
    app: FastAPI = FastAPI(
        title="aur-metadata",
        description="为 aur-auto-update 提供应用版本与下载链接的元数据服务",
        version=_app_version(),
        lifespan=lifespan,
    )
    app.state.config = config
    app.state.packages = packages
    app.include_router(v1_router, prefix="/api/v1")
    register_exception_handlers(app)
    return app


def _debug_extract(
    config: AppConfig, packages: list[PackageConfig], name: str
) -> int:
    """按包配置拉取版本源并试提取，打印结果（调试 packages.toml 规则用）。

    走与采集一致的 Fetcher + parser 路径，但不落库、不下载安装包。
    """
    pkg: PackageConfig | None = next((p for p in packages if p.name == name), None)
    if pkg is None:
        known: str = "、".join(p.name for p in packages)
        print(f"未找到包 {name!r}；可用包：{known}", file=sys.stderr)
        return 1
    parser = get_parser(pkg.parser_type, pkg.parser_config, app_config=config)

    async def _run() -> None:
        async with httpx.AsyncClient(
            timeout=config.http.default_timeout, follow_redirects=True
        ) as client:
            fetcher: Fetcher = Fetcher(client, config.http, config.github)
            text: str | None = await fetcher.fetch_text(
                pkg.fetch_url, parser.get_request_headers()
            )
        if text is None:
            print(f"版本源抓取失败：{pkg.fetch_url}", file=sys.stderr)
            return
        if isinstance(parser, PackageFileVersionParser):
            # 版本来自安装包文件头部（下载后提取），文本响应无版本可解析
            print("version: （安装包头部提取，本命令仅验证 URL 定位）")
        else:
            print(f"version: {parser.parse_version(text)}")
        for arch in pkg.archs:
            print(f"url[{arch}]: {parser.parse_url(arch, text)}")

    asyncio.run(_run())
    return 0


def _healthcheck(port: int) -> int:
    """请求自身接口判断服务是否就绪，供容器 HEALTHCHECK 调用。

    端口由调用方按「命令行覆盖 > 配置」确定，与 serve 走同一套取值逻辑。
    除 HTTP 200 外还要求响应体是业务成功码，避免同端口上别的服务返回 200
    页面时被误判为就绪；列表接口会读数据库，因此同时覆盖「应用已启动」和
    「数据库可用」（尚无快照时该接口仍返回 200）。
    """
    url: str = f"http://127.0.0.1:{port}/api/v1/packages"
    try:
        with urllib.request.urlopen(url, timeout=4) as response:
            if response.status != 200:
                return 1
            body: object = json.loads(response.read())
    except (OSError, ValueError):
        return 1
    return 0 if isinstance(body, dict) and body.get("code") == 0 else 1


def _migrate(
    config: AppConfig,
    packages: list[PackageConfig],
    *,
    prune: bool,
    dry_run: bool,
) -> int:
    """手动执行包配置迁移与清理，打印计划或结果摘要。"""

    async def _run() -> int:
        await init_db(config.database.sqlite_path)
        try:
            report = await migrate_packages_config(
                packages, prune=prune, dry_run=dry_run
            )
        finally:
            await close_db()
        print(format_report(report))
        return 0

    return asyncio.run(_run())


def main() -> int:
    """CLI 入口：默认启动 uvicorn 服务；支持 debug-extract / healthcheck / migrate"""
    _configure_logging()

    parser = argparse.ArgumentParser(description="aur-metadata 元数据服务")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="配置文件路径（默认搜索 configs/config.toml 与仓库根 "
        "projects/aur-metadata/configs/config.toml，可被环境变量 APP_CONFIG 覆盖）",
    )
    parser.add_argument(
        "--packages",
        type=Path,
        default=None,
        help="包采集定义路径（默认搜索 configs/packages.toml 与仓库根 "
        "projects/aur-metadata/configs/packages.toml，可被环境变量 APP_PACKAGES 覆盖）",
    )
    parser.add_argument("--host", default=None, help="覆盖配置文件的监听地址")
    parser.add_argument("--port", type=int, default=None, help="覆盖配置文件的监听端口")
    parser.add_argument(
        "--prune",
        action="store_true",
        help="（仅 migrate）硬删除不在 packages.toml 中的孤儿包（含历史快照）",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="（仅 migrate）只预览迁移计划，不写入数据库",
    )
    parser.add_argument(
        "command",
        nargs="?",
        choices=("serve", "debug-extract", "healthcheck", "migrate"),
        default="serve",
        help="serve 启动服务（默认）；debug-extract 按包配置试提取版本与 URL；"
        "healthcheck 探测自身 HTTP 端口是否就绪；migrate 迁移并清理 packages 表",
    )
    parser.add_argument("package", nargs="?", default=None, help="debug-extract 的包名")
    args = parser.parse_args()

    if (args.prune or args.dry_run) and args.command != "migrate":
        parser.error("--prune 与 --dry-run 仅适用于 migrate 子命令")

    config = load_config(args.config)
    if args.command == "healthcheck":
        return _healthcheck(args.port if args.port is not None else config.server.port)

    packages = load_packages(args.packages)
    if args.command == "migrate":
        return _migrate(config, packages, prune=args.prune, dry_run=args.dry_run)
    if args.command == "debug-extract":
        if args.package is None:
            parser.error("debug-extract 需要提供包名（可用包见 packages.toml）")
        return _debug_extract(config, packages, args.package)
    if args.package is not None:
        parser.error(f"未知命令 {args.package!r}（用法：aur-metadata debug-extract <包名>）")

    uvicorn.run(
        create_app(config, packages),
        host=args.host if args.host is not None else config.server.host,
        port=args.port if args.port is not None else config.server.port,
    )
    return 0
