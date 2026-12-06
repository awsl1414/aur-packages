"""AUR 包自动更新工具命令行入口"""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from aur_auto_update.notifications import build_notifier
from aur_auto_update.services.package_updater import PackageUpdater, UpdateSummary
from aur_notify import Alert


def _configure_logging() -> None:
    """配置日志格式"""
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )


async def _notify_failure(updater: PackageUpdater, summary: UpdateSummary) -> None:
    """投递失败告警。投递异常只记日志，绝不改变本次运行的退出码。"""
    log = logging.getLogger(__name__)
    notifier = build_notifier(updater.config.settings.notifications)
    if not notifier.enabled:
        level = logging.WARNING if notifier.misconfigured else logging.INFO
        log.log(level, "跳过失败告警：%s", notifier.disabled_reason)
        return
    failed = len(summary.failures) + len(summary.invalid)
    alert = Alert(
        source="aur-auto-update",
        title=f"aur-auto-update: {failed} 个包更新失败",
        body=_format_failure_alert(summary),
    )
    try:
        await notifier.notify(alert)
    except Exception:
        log.exception("投递失败告警时发生异常")


def _format_failure_alert(summary: UpdateSummary) -> str:
    """把失败汇总渲染成一条告警正文，包名与原因各占一行"""
    lines: list[str] = []
    for name, reason in sorted(summary.failures.items()):
        lines.append(f"{name}: {reason}")
    for name in summary.invalid:
        lines.append(f"{name}: 不在 config.yaml 的包配置中")
    if not lines:
        return f"{summary.total - len(summary.succeeded)} 个包更新失败（原因见日志）"
    return "\n".join(lines)


def _write_summary(summary_path: Path, summary: UpdateSummary) -> None:
    """写出结构化汇总。文件只在更新流程完整跑完后生成：CI 以「文件是否存在」区分
    『部分包失败』（存在，按 ``failures`` 逐包隔离）与『进程崩溃』（缺失，整体中止）。
    """
    payload = {
        "total": summary.total,
        "succeeded": summary.succeeded,
        "invalid": summary.invalid,
        "failures": summary.failures,
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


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

        if args.summary_file is not None:
            _write_summary(args.summary_file, summary)

        if summary.failed:
            await _notify_failure(updater, summary)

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
        "--summary-file",
        type=Path,
        default=None,
        help="将本轮更新汇总写入 JSON 文件；更新流程未跑完（如进程崩溃）时不生成",
    )

    args = parser.parse_args()

    return asyncio.run(_dispatch(args))
