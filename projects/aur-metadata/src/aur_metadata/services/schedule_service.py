"""定时采集调度服务

基于 APScheduler 4：每包一个独立 task + 一个 schedule，按 ``packages`` 表的
schedule_type（interval / cron）触发；采集与落库委托
``PackageService.collect_version``，本服务只负责注册 task/schedule、执行回调。

每包独立 task 是必需的：APScheduler 默认 ``task_defaults.max_running_jobs=1``，
多个 schedule 共用同一 task 会串行排队，排在队尾的包长期轮不到采集。独立 task
各自受执行器约束，互不阻塞。

``misfire_grace_time`` 显式设为 ``None``——迟到任务照常执行，不再被静默丢弃；
积压由 ``CoalescePolicy.latest``（默认）与每 task ``max_running_jobs=1`` 收敛。

scheduler 实例由 ``cli.py`` 的 lifespan 通过 ``async with AsyncScheduler()``
管理生命周期。
"""

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from apscheduler import (
    AsyncScheduler,
    ConflictPolicy,
    JobOutcome,
    JobReleased,
    TaskLookupError,
)
from apscheduler.abc import Subscription
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from tortoise.exceptions import DoesNotExist

from aur_metadata.config import AppConfig, SchedulerConfig
from aur_metadata.models import Package
from aur_metadata.services.package_service import CollectFailedError, PackageService
from aur_metadata.services.registry_loader import load_registry_from_db

logger = logging.getLogger(__name__)

# schedule/task id 前缀：``pkg-<id>-version``
_ID_PREFIX = "pkg-"
_ID_SUFFIX = "-version"


def _task_id(package_id: int) -> str:
    """每包独立 task 与 schedule 共用的 id"""
    return f"{_ID_PREFIX}{package_id}{_ID_SUFFIX}"


def _parse_package_id(schedule_id: str) -> int | None:
    """从 ``pkg-<id>-version`` 解析 package_id；非本服务创建的 schedule 返回 None"""
    if not (schedule_id.startswith(_ID_PREFIX) and schedule_id.endswith(_ID_SUFFIX)):
        return None
    middle: str = schedule_id[len(_ID_PREFIX) : -len(_ID_SUFFIX)]
    return int(middle) if middle.isdigit() else None


class ScheduleService:
    """定时采集调度服务"""

    def __init__(
        self,
        scheduler: AsyncScheduler,
        package_service: PackageService,
        scheduler_cfg: SchedulerConfig,
        app_config: AppConfig,
    ) -> None:
        self._scheduler = scheduler
        self._svc = package_service
        self._cfg = scheduler_cfg
        self._app_config = app_config
        self._tz = ZoneInfo(scheduler_cfg.timezone)
        # schedule id → 配置签名：reload 时据此跳过未变更项，保留其计时避免重置
        self._schedule_signatures: dict[str, tuple[str, int | None, str | None]] = {}
        # JobReleased 订阅句柄：start 只订阅一次，stop 时注销，避免重复订阅导致 N 倍日志
        self._job_subscription: Subscription | None = None

    async def start(self, pkgs: list[Package]) -> None:
        """启动调度器并注册所有包的 task/schedule。

        ``pkgs`` 由 lifespan 从 ``load_registry_from_db`` 取得，避免重复查库。
        """
        if self._job_subscription is None:
            self._job_subscription = self._scheduler.subscribe(
                self._on_job_released, JobReleased
            )
        for pkg in pkgs:
            await self._add_schedule(pkg, fire_now=self._cfg.run_on_startup)
        await self._scheduler.start_in_background()
        logger.info("定时采集调度器已启动，共 %d 个包", len(pkgs))

    def _on_job_released(self, event: JobReleased) -> None:
        """记录被误期或异常结束的任务，补上 APScheduler 静默丢弃的观测缺口"""
        if event.outcome in (JobOutcome.missed_start_deadline, JobOutcome.error):
            logger.warning(
                "调度任务 %s 结束异常：outcome=%s schedule=%s",
                event.task_id,
                event.outcome.name,
                event.schedule_id,
            )

    async def _add_schedule(self, pkg: Package, fire_now: bool) -> None:
        """注册单个包的独立 task 与 schedule，conflict_policy=replace 便于 reload 更新。

        ``configure_task`` 必须每次启动重新执行：bound method 无法序列化为
        ``func_ref``，task 的可调用对象只存在于进程内存（MemoryDataStore 重启即
        清空），换成持久化 datastore 前必须另行处理。

        ``fire_now`` 控制 interval 模式首火：仅服务真正启动时按 run_on_startup
        立即采集；reload 场景恒为 False（等下次自然触发）。
        """
        task_id: str = _task_id(pkg.id)
        await self._scheduler.configure_task(
            task_id,
            func=self._collect_version,
            max_running_jobs=1,
            misfire_grace_time=None,
        )
        await self._scheduler.add_schedule(
            task_id,
            self._build_trigger(pkg, fire_now),
            id=task_id,
            kwargs={"package_id": pkg.id},
            max_jitter=self._cfg.jitter_seconds,
            conflict_policy=ConflictPolicy.replace,
        )
        self._schedule_signatures[task_id] = self._schedule_signature(pkg)

    def _schedule_signature(self, pkg: Package) -> tuple[str, int | None, str | None]:
        """调度相关配置签名：变更才需重建 schedule"""
        return (pkg.schedule_type, pkg.interval_seconds, pkg.cron_expr)

    def _build_trigger(
        self, pkg: Package, fire_now: bool
    ) -> IntervalTrigger | CronTrigger:
        """按 schedule_type 构造触发器。

        cron：按表达式从下一个匹配时刻触发（天然不在启动即跑），用配置时区。
        interval：``fire_now=True`` 时启动即触发一次（仅服务启动且 run_on_startup 时）；
        否则把首次推迟一个间隔，避免 reload 或每次重启都把所有包采集一遍。
        """
        if pkg.schedule_type == "cron":
            # schema CHECK 保证 cron 模式下 cron_expr 非空
            if pkg.cron_expr is None:
                raise ValueError(f"包 {pkg.name} 配置为 cron 模式但缺少 cron_expr")
            return CronTrigger.from_crontab(pkg.cron_expr, timezone=self._tz)
        # schema CHECK 保证 interval 模式下 interval_seconds 非空
        if pkg.interval_seconds is None:
            raise ValueError(
                f"包 {pkg.name} 配置为 interval 模式但缺少 interval_seconds"
            )
        if fire_now:
            return IntervalTrigger(seconds=pkg.interval_seconds)
        # 推迟首次触发到当前时刻 + 一个间隔
        start_time = datetime.now(self._tz) + timedelta(seconds=pkg.interval_seconds)
        return IntervalTrigger(seconds=pkg.interval_seconds, start_time=start_time)

    async def _collect_version(self, package_id: int) -> None:
        """定时回调：委托 PackageService 采集版本。全程兜底——单包失败不影响 scheduler"""
        try:
            pkg: Package = await Package.get(id=package_id)
        except DoesNotExist:
            logger.warning("package_id=%s 不存在，跳过采集", package_id)
            return
        # 其余 DB 异常向上抛给 APScheduler 记录（job 级失败不影响调度器）

        try:
            await self._svc.collect_version(pkg.name)
        except CollectFailedError:
            # 版本域失败：svc 已落 failed 审计行并触发过失败告警出口，这里不重复告警
            if self._svc.alert_enabled:
                logger.warning("采集 %s 版本失败（已触发告警）", pkg.name)
            else:
                logger.warning(
                    "采集 %s 版本失败（未配置可用告警渠道，跳过告警）", pkg.name
                )
        except Exception:
            # 审计之外的意外异常（如 DB 故障）同样交给告警通道，避免静默
            logger.exception("采集 %s 异常", pkg.name)
            await self._svc.emit_failure_alert(pkg.name, "采集异常（见服务日志）")
            if not self._svc.alert_enabled:
                logger.warning(
                    "采集 %s 异常（未配置可用告警渠道，跳过告警）", pkg.name
                )

    async def reload(self) -> list[str]:
        """重新从 DB 加载包配置并同步调度：重建 registry + schedule。

        覆盖 packages 表的新增、修改（fetch_url/archs/parser_type/schedule_*/enabled）
        与删除。返回当前 enabled 包名列表。

        - load_registry_from_db 已剔除坏行并只查一次库，此处复用其结果不再重复查询
        - 仅重建配置签名变更或新增的 schedule，未变更项保留计时，避免 reload 把
          interval next-fire 重置为 now+interval 而跳过即将到期的采集
        - reload 恒用 ``fire_now=False``，避免 reload 退化为全量立即采集；代价是
          新增包要等一个间隔才有首条快照，期间 GET 返回 503，需立即取数时用
          ``POST /packages/{name}/refresh``
        - 清理已删除/停用包的运行时状态（svc 持有的锁与节流记录），防止内存只增不减
        """
        # 1. 重建内存 registry，复用 valid_pkgs 同步调度（不重复查库）
        new_registry, pkgs = await load_registry_from_db(self._app_config)
        self._svc.registry.replace_all(new_registry.list_all())

        # 2. 清理已删/停用包的运行时状态（锁 + 节流记录），reload 是天然清理时机
        enabled_names: set[str] = {p.name for p in pkgs}
        self._svc.prune_runtime(enabled_names)

        # 3. 同步 schedule：移除已停用/已删项，新增/更新变更项
        enabled_ids: set[int] = {p.id for p in pkgs}
        existing_ids: set[int] = {
            pid
            for s in await self._scheduler.get_schedules()
            if (pid := _parse_package_id(s.id)) is not None
        }
        for pid in existing_ids - enabled_ids:
            sid: str = _task_id(pid)
            await self._scheduler.remove_schedule(sid)
            # 一并移除 task 定义：AsyncScheduler 没有 remove_task，须走 data_store，
            # 否则长期运行的服务会为已删/停用包累积孤儿 task 与 bound method 引用
            try:
                await self._scheduler.data_store.remove_task(sid)
            except TaskLookupError:
                pass
            self._schedule_signatures.pop(sid, None)
        for pkg in pkgs:
            sid: str = _task_id(pkg.id)
            if self._schedule_signatures.get(sid) == self._schedule_signature(pkg):
                continue  # 调度配置未变更 → 保留现有计时
            await self._add_schedule(pkg, fire_now=False)

        logger.info("配置已重载，enabled=%d", len(pkgs))
        return [p.name for p in pkgs]

    async def stop(self) -> None:
        """停止调度器并等待彻底退出，注销事件订阅"""
        await self._scheduler.stop()
        await self._scheduler.wait_until_stopped()
        if self._job_subscription is not None:
            self._job_subscription.unsubscribe()
            self._job_subscription = None
        logger.info("定时采集调度器已停止")
