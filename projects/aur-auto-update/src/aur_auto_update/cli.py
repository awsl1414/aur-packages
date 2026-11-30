"""AUR 包自动更新工具命令行入口"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path

from aur_auto_update.electron_inspector import (
    Decision,
    ElectronReport,
    NativeModuleKind,
    decide,
    detect_arch,
    official_electron_available,
    probe_electron,
    resolve_root,
)
from aur_auto_update.services.package_updater import PackageUpdater


def _configure_logging() -> None:
    """配置日志格式"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


def _format_report(pkgbuild: Path, report: ElectronReport) -> str:
    """把判定结果渲染成人类可读的报告。

    结论行放在末尾，便于 CI 与 shell 直接取最后一行。
    """
    probe = report.probe
    lines: list[str] = [f"包: {pkgbuild.parent.name}"]
    lines.append(
        f"上游 Electron: {probe.version or '未知'}"
        + (f"（主版本 {probe.major}）" if probe.major is not None else "")
    )
    official = "是" if report.official_major_available else "否"
    if probe.major is not None:
        lines.append(f"Arch 官方提供 electron{probe.major}：{official}")
    napi = sum(1 for m in probe.native_modules if m.kind is NativeModuleKind.NAPI)
    legacy = len(probe.legacy_modules)
    lines.append(f"原生模块: N-API {napi} 个 / 传统 ABI {legacy} 个")
    if probe.legacy_modules:
        for module in probe.legacy_modules[:5]:
            lines.append(f"  - 传统 ABI: {module.path.name}")
    lines.append(f"ELECTRON_RUN_AS_NODE: {'是' if probe.run_as_node else '否'}")
    lines.append(f"内置自更新: {'是' if probe.self_update else '否'}")
    arch = detect_arch(probe.app_dir.parent) if probe.app_dir else None
    if arch is not None:
        lines.append(f"产物架构: {arch.value}")
    lines.append("依据:")
    lines.extend(f"  - {reason}" for reason in report.reasons)
    if report.notes:
        lines.append("注意:")
        lines.extend(f"  - {note}" for note in report.notes)
    lines.append(
        "结论: system（应用装 /usr/lib/<pkgname>/，depends 含 electron主版本号）"
        if report.decision is Decision.SYSTEM
        else "结论: bundle（完整分发装 /opt/<AppName>/，chmod 4755 chrome-sandbox）"
    )
    return "\n".join(lines)


def _inspect_electron(args: argparse.Namespace) -> int:
    """按 docs/electron-packaging.md 判定打包方案。"""
    pkgbuild = Path(args.inspect_electron)
    if not pkgbuild.is_file():
        print(f"找不到 PKGBUILD: {pkgbuild}", file=sys.stderr)
        return 1

    root = resolve_root(pkgbuild)
    if root is None:
        print(
            f"未找到已解包产物（{pkgbuild.parent}/src 或 {pkgbuild.parent}/pkg）；"
            "先执行 makepkg --nobuild 或手工解包后再判定",
            file=sys.stderr,
        )
        return 1

    probe = probe_electron(root, pkgbuild=pkgbuild)
    available = official_electron_available(probe.major) if probe.major is not None else False
    print(_format_report(pkgbuild, decide(probe, official_available=available)))
    return 0


async def _dispatch(args: argparse.Namespace) -> int:
    """按命令行参数执行对应操作，确保资源在退出前释放"""
    updater = PackageUpdater(args.config)

    try:
        # 列出所有包
        if args.list:
            updater.list_available_packages()
            return 0

        # 更新指定的包；不带参数时默认更新所有包
        if args.package:
            summary = await updater.update_packages(args.package)
        else:
            summary = await updater.update_all_packages()
        # 存在无效包名，或有进入流程的包未成功 → 非零退出码，供 CI/cron 探测
        return 1 if summary.failed else 0
    finally:
        await updater.close()


def main() -> int:
    """CLI 入口，处理命令行参数并执行相应操作"""
    _configure_logging()

    parser = argparse.ArgumentParser(description="AUR 包自动更新工具")
    parser.add_argument(
        "--config",
        "-c",
        type=Path,
        default=Path("config.yaml"),
        help="配置文件路径（默认 config.yaml，相对当前目录；配置内的相对路径以配置文件所在目录为基准）",
    )
    parser.add_argument(
        "--package", "-p", nargs="+", metavar="NAME", help="更新指定的包（可指定多个）"
    )
    parser.add_argument("--list", "-l", action="store_true", help="列出所有可用的包")
    parser.add_argument(
        "--inspect-electron",
        metavar="PKGBUILD",
        help="判定 Electron 包应使用系统 Electron 还是捆绑上游运行时（读已解包产物）",
    )

    args = parser.parse_args()

    # 判定命令不依赖 config.yaml，且不应为它加载并校验整份配置
    if args.inspect_electron:
        return _inspect_electron(args)

    return asyncio.run(_dispatch(args))
