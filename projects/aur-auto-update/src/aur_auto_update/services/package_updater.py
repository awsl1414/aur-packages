"""
包更新器
整合fetch、parse和update三个流程

架构设计：
1. 并行更新所有维护的 AUR 包（使用 asyncio.gather）
2. 上游解析优先由 aur-metadata 的 API 完成，客户端消费
   {version, urls, download_urls, hashes} 结构；GitHub 来源包在 API 请求失败时回退到
   本地 release 解析
3. 校验和优先取 API 的 hashes（服务端声明 compute_hashes 的包，由国内部署的 metadata
   计算）；只要该架构生效算法有值就无条件采用、不下载。取不到时才按 download_urls
   （QQ 等鉴权源的实时签名链接；缺失时退回 urls）下载安装包后本地计算。三条版本
   路径（前进 / 未变 / 降级）取数规则一致：服务端值与同快照的 version/urls 绑定且
   每轮采集重算，判定上与同轮下载结果等价
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from aur_auto_update.config import ConfigLoader, PackageConfig, VcsSourceConfig
from aur_auto_update.constants import ArchEnum
from aur_auto_update.fetcher import Fetcher
from aur_auto_update.parsers.api_parser import ApiParser, ParsedPackage
from aur_auto_update.pkgbuild_editor import PKGBUILDEditor
from aur_auto_update.services.github_release_service import GithubReleaseService
from aur_auto_update.services.package_version_provider import PackageVersionProvider
from aur_auto_update.services.vcs_version_service import VcsVersionService
from aur_auto_update.utils.downloader import Downloader
from aur_auto_update.utils.hash import calculate_file_hash
from aur_auto_update.utils.url_utils import generate_download_filename
from aur_auto_update.utils.version_utils import compare_versions

logger = logging.getLogger(__name__)


@dataclass
class _RunState:
    """一次运行内累积的失败原因，按包名去重保留首个原因"""

    failures: dict[str, str] = field(default_factory=dict)

    def record(self, package_name: str, reason: str) -> None:
        self.failures.setdefault(package_name, reason)


@dataclass(frozen=True)
class UpdateSummary:
    """一轮更新的结果汇总，供 CLI 决定退出码与写出结构化摘要。

    ``total`` 仅统计实际进入更新流程的包；被配置禁用或缺 PKGBUILD 属预期跳过，
    不计入。``invalid`` 为请求了但不在配置中的包名，属调用错误。进入流程的包
    要么在 ``succeeded``、要么在 ``failures``，两者互斥且并集等于 ``total``。
    """

    total: int
    succeeded: list[str] = field(default_factory=list)
    invalid: list[str] = field(default_factory=list)
    # 失败包 → 原因。告警据此给出可操作的内容；成功路径不写。
    failures: dict[str, str] = field(default_factory=dict)

    @property
    def failed(self) -> bool:
        """是否应视为失败：存在无效包名，或有进入流程的包未更新成功"""
        return bool(self.invalid) or len(self.succeeded) < self.total


class PackageUpdater:
    """包更新器，整合fetch、parse和update流程"""

    def __init__(self, config_path: str | Path = "config.yaml") -> None:
        # 加载配置（相对路径相对当前工作目录解析；配置内的相对路径以
        # 配置文件所在目录为基准）
        self.config = ConfigLoader.load_from_yaml(config_path)

        # 从配置中获取下载设置
        download_settings = self.config.settings.download

        # 初始化下载器（计算校验和时下载安装包）。构造即检测 aria2c，置于
        # Fetcher 之前：缺失时在此抛错，不会留下已创建的 httpx 客户端
        self.downloader = Downloader(
            max_retries=download_settings.max_retries,
            retry_wait=download_settings.retry_wait,
            timeout=download_settings.timeout,
            connections=download_settings.connections,
            show_progress=download_settings.show_progress,
            verify_ssl=not self.config.settings.ignore_ssl_errors,
        )

        # 初始化 Fetcher（复用下载设置的超时与重试参数；metadata API 的
        # 429/5xx 瞬时错误由 Fetcher 指数退避重试）
        self.fetcher = Fetcher(
            timeout=download_settings.timeout,
            max_retries=download_settings.max_retries,
            retry_wait=download_settings.retry_wait,
            verify_ssl=not self.config.settings.ignore_ssl_errors,
        )

        # 唯一解析器：消费 metadata API 的统一响应
        self.parser = ApiParser()

        # 版本来源：metadata 优先，GitHub 来源包在失败时回退到本地 release 解析
        self.version_provider = PackageVersionProvider(
            self.fetcher,
            self.parser,
            GithubReleaseService(self.fetcher),
        )

        # VCS 包的版本来源：git ls-remote，与上面的 metadata/GitHub 链路完全独立
        self.vcs_version_service = VcsVersionService()

        # 配置文件所在目录为 PKGBUILD 与下载目录的解析基准
        # （config.yaml 位于仓库根，故即仓库根）
        self.pkgbuild_root = self.config.base_dir

    async def close(self) -> None:
        """释放资源"""
        await self.fetcher.client.aclose()

    def _build_fetch_url(self, package_name: str) -> str:
        """拼接 metadata API 查询 URL：{base_url}/{name}"""
        base_url = self.config.settings.api.base_url.rstrip("/")
        return f"{base_url}/{package_name}"

    def _get_pkgbuild_path(self, pkgbuild_relative_path: str) -> Path:
        """
        获取PKGBUILD文件的完整路径

        相对路径以仓库根目录（self.pkgbuild_root）为基准解析，
        与 config.yaml 中 packages/xxx/PKGBUILD 的写法一致。

        Args:
            pkgbuild_relative_path: PKGBUILD的相对路径

        Returns:
            PKGBUILD的完整路径
        """
        # 如果路径已经是绝对路径，直接返回
        pkgbuild_path = Path(pkgbuild_relative_path)
        if pkgbuild_path.is_absolute():
            return pkgbuild_path

        # 否则，将其与pkgbuild_root结合
        full_path = self.pkgbuild_root / pkgbuild_relative_path
        return full_path

    def _check_pkgbuild_exists(self, package_config: PackageConfig) -> bool:
        """
        检查 PKGBUILD 文件是否存在

        Args:
            package_config: 包配置

        Returns:
            True 如果文件存在，False 否则
        """
        pkgbuild_path = self._get_pkgbuild_path(package_config.pkgbuild)
        if not pkgbuild_path.exists():
            logger.warning("  跳过: PKGBUILD 文件不存在: %s", pkgbuild_path)
            return False
        return True

    async def _get_checksums(
        self,
        parsed: ParsedPackage,
        supported_archs: list[ArchEnum],
        package_name: str,
        new_version: str,
        hash_algorithm: str,
        verify_only: bool = False,
    ) -> tuple[dict[str, str], bool]:
        """取得各架构校验和：优先取 metadata 响应的 ``hashes``，缺失的架构下载本地计算。

        ``hashes`` 中该架构存在生效算法的值时直接使用，不再下载——这正是把计算
        放在国内 metadata 一侧的意义：境外 CI 省掉一次安装包下载。取不到时（包未
        开启服务端计算、该架构计算失败，或只提供了别的算法）回退下载，链接优先
        ``parsed.download_urls``（QQ 等鉴权源的实时签名链接），缺失时退回
        ``parsed.urls``。三条版本路径共用这一规则，没有强制本地下载的旁路。

        回退只在 ``parsed.hashes_expected`` 为真时告警：那时服务端承诺了校验和，
        缺值属异常，静默成多一次下载会掩盖服务端故障；为假或字段缺失（旧服务端）
        时本地计算是设计内的路径。

        返回 ``(checksums, success)``。写路径（``verify_only=False``）在任一应算架构
        既无服务端值也下载失败、或仍有架构未获得校验和时返回 ``False``（放弃更新，
        避免新 pkgver 配旧校验和）。``verify_only=True`` 不因单个架构失败而整体失败，
        只记告警；只有所有架构既无服务端值、也无下载 URL 时才返回 ``False``。两种
        模式下的 ``checksums`` 都可能只覆盖部分架构，调用方需自行检查空字典。
        """
        checksums, arch_urls, missing_url = self._split_checksum_sources(
            parsed, supported_archs, hash_algorithm
        )

        if checksums:
            logger.info("  采用服务端校验和: %s", sorted(checksums))

        # 先判 URL 完整性再下载：写路径缺任一架构都会整体放弃（见下方完整性校验），
        # 提前返回可避免白下载其余架构的几百 MB 安装包
        if missing_url and not verify_only:
            logger.error("  以下架构无下载 URL，放弃更新: %s", missing_url)
            return {}, False
        if not arch_urls:
            if not checksums:
                logger.error("  所有支持架构均无下载 URL 且无服务端校验和")
                return {}, False
            # 服务端已覆盖全部架构，无需下载
            return checksums, True

        logger.info("  下载安装包并本地计算校验和: %s", list(arch_urls))
        downloaded, success = await self._download_and_verify(
            package_name,
            new_version,
            arch_urls,
            hash_algorithm,
            verify_only=verify_only,
        )
        if not success:
            return downloaded, False

        checksums.update(downloaded)

        # 完整性校验：缺失架构会把旧文件的校验和随新 pkgver 一起留在 PKGBUILD，
        # makepkg 校验必炸，故写路径视为整体失败
        missing = [
            arch.value for arch in supported_archs if arch.value not in checksums
        ]
        if missing:
            if verify_only:
                logger.warning(
                    "  以下架构未获得校验和（仅验证模式，不中断）: %s", missing
                )
                return checksums, True
            logger.error("  以下架构未获得校验和，放弃更新: %s", missing)
            return checksums, False
        return checksums, True

    def _split_checksum_sources(
        self,
        parsed: ParsedPackage,
        supported_archs: list[ArchEnum],
        hash_algorithm: str,
    ) -> tuple[dict[str, str], dict[str, str], list[str]]:
        """拆分校验和来源，返回 ``(服务端已有值, 需下载的架构 URL, 无 URL 的架构)``。

        有生效算法值就无条件采用；只有缺值的架构才进下载集合。回退架构要一次性
        收齐再告警，避免逐架构刷屏，并让「服务端应给未给」在日志里可区分于按设计
        的本地计算。
        """
        checksums: dict[str, str] = {}
        arch_urls: dict[str, str] = {}
        missing_url: list[str] = []
        fallback_archs: list[str] = []
        for arch in supported_archs:
            server_value = parsed.hashes.get(arch.value, {}).get(hash_algorithm)
            if server_value:
                checksums[arch.value] = server_value
                continue

            fallback_archs.append(arch.value)
            url = parsed.download_urls.get(arch.value) or parsed.urls.get(arch.value)
            if url:
                arch_urls[arch.value] = url
            else:
                missing_url.append(arch.value)
                logger.error("  %s 架构缺少下载 URL，无法计算校验和", arch.value)

        if fallback_archs and parsed.hashes_expected:
            logger.warning(
                "  服务端校验和缺失（hashes_expected=true），回退本地计算: %s",
                fallback_archs,
            )
        return checksums, arch_urls, missing_url

    async def _download_and_verify(
        self,
        package_name: str,
        new_version: str,
        arch_urls: dict[str, str],
        hash_algorithm: str,
        verify_only: bool = False,
    ) -> tuple[dict[str, str], bool]:
        """
        下载文件并计算校验和

        使用 Downloader 的并发下载功能，并行下载单个包的所有架构
        """
        # 下载目录，相对配置文件所在目录解析；目录由 Downloader 按目标路径创建
        download_dir = self.pkgbuild_root / "downloads"

        downloads = {
            arch: (
                url,
                download_dir
                / generate_download_filename(
                    package_name, new_version, arch, url, default_extension=".deb"
                ),
            )
            for arch, url in arch_urls.items()
        }

        # 使用 Downloader 并行下载所有架构
        download_results = await self.downloader.download_all(downloads)

        checksums = {}
        failed_archs = []

        for arch, result in download_results.items():
            if not result.success:
                if not verify_only:
                    logger.error("  %s 架构下载失败: %s", arch, result.error)
                    failed_archs.append(arch)
                else:
                    logger.warning("  %s 架构下载失败: %s", arch, result.error)
                continue

            if result.file_path is None:
                if not verify_only:
                    logger.error("  %s 架构文件路径为空", arch)
                    failed_archs.append(arch)
                else:
                    logger.warning("  %s 架构文件路径为空", arch)
                continue

            checksum = await self._calculate_checksum(result.file_path, hash_algorithm)
            checksums[arch] = checksum
            logger.info("  %s 架构哈希验证通过: %s", arch, checksum)

        if not verify_only and (failed_archs or not checksums):
            if failed_archs:
                logger.error(
                    "  %d 个架构下载失败: %s", len(failed_archs), failed_archs
                )
            if not checksums:
                logger.error("  没有成功下载任何架构的文件")
            return {}, False

        return checksums, True

    async def update_package(
        self,
        package_name: str,
        package_config: PackageConfig,
        *,
        failure_sink: Callable[[str], None] | None = None,
    ) -> bool:
        """更新单个包。

        ``failure_sink`` 接收失败原因，供告警汇总使用；不传则只返回布尔值。
        """

        def fail(reason: str) -> bool:
            if failure_sink is not None:
                failure_sink(reason)
            return False

        logger.info("开始更新包: %s", package_name)

        try:
            # VCS 包没有发布产物，走独立的版本查询路径，不请求 metadata
            if package_config.vcs is not None:
                ok = await self._update_vcs_package(
                    package_name, package_config, package_config.vcs
                )
                return ok or fail("VCS 包更新失败（远端探测或 PKGBUILD 写入，见日志）")

            # 获取生效的哈希算法（包级覆盖 > 全局默认），同时决定 API 查询参数
            hash_algorithm = package_config.get_effective_hash_algorithm(
                self.config.settings.hash_algorithm
            )

            # 1. 获取版本信息：metadata API 优先，GitHub 来源包在失败时回退
            fetch_url = self._build_fetch_url(package_config.name)
            logger.info("  1. 从 %s 获取版本信息...", fetch_url)
            parsed = await self.version_provider.fetch(package_config, fetch_url)
            if parsed is None:
                logger.error("  无法获取版本信息")
                return fail("无法获取版本信息（metadata API 与 GitHub 回退均失败）")

            # 2. 解析版本信息（provider 已返回结构化结果）
            logger.info("  2. 解析版本信息...")
            new_version = parsed.version
            logger.info("  最新版本: %s", new_version)

            # 3. 检查当前版本
            pkgbuild_path = self._get_pkgbuild_path(package_config.pkgbuild)
            logger.info("  PKGBUILD路径: %s", pkgbuild_path)

            if not pkgbuild_path.exists():
                logger.error("  PKGBUILD文件不存在: %s", pkgbuild_path)
                return fail(f"PKGBUILD 不存在: {package_config.pkgbuild}")

            editor = PKGBUILDEditor(pkgbuild_path)
            current_version = editor.get_pkgver()
            logger.info("  当前版本: %s", current_version)

            # 获取包支持的架构
            supported_archs = package_config.get_supported_archs()

            # 版本比较
            version_comparison = compare_versions(new_version, current_version)

            if version_comparison <= 0:
                # 当前版本 >= 新版本，仅验证哈希
                ok = await self._handle_version_not_newer(
                    package_name,
                    new_version,
                    current_version,
                    version_comparison,
                    editor,
                    parsed,
                    supported_archs,
                    hash_algorithm,
                )
                return ok or fail("版本未前进时校验失败（见日志）")

            # 版本更新流程
            ok = await self._handle_version_update(
                package_name,
                new_version,
                editor,
                parsed,
                supported_archs,
                package_config,
                hash_algorithm,
            )
            return ok or fail("下载安装包或计算校验和失败（版本未写入）")

        except Exception as exc:
            logger.exception("更新包 %s 时发生异常", package_name)
            return fail(f"更新异常: {exc}")

    async def _update_vcs_package(
        self,
        package_name: str,
        package_config: PackageConfig,
        vcs: VcsSourceConfig,
    ) -> bool:
        """更新 VCS 包：比对远端提交短 SHA，只改 pkgver 与 pkgrel。

        ``source`` 与校验和字段一律不动：VCS 源的校验和约定为 ``SKIP``，
        ``source`` 由维护者手写。
        """
        pkgbuild_path = self._get_pkgbuild_path(package_config.pkgbuild)
        logger.info("  PKGBUILD路径: %s", pkgbuild_path)
        if not pkgbuild_path.exists():
            logger.error("  PKGBUILD文件不存在: %s", pkgbuild_path)
            return False

        editor = PKGBUILDEditor(pkgbuild_path)
        current_version = editor.get_pkgver()
        logger.info("  当前版本: %s", current_version)

        logger.info("  查询远端提交: %s %s", vcs.repo, vcs.ref)
        remote_sha = await self.vcs_version_service.probe(
            vcs.repo, vcs.ref, vcs.short_sha_length
        )
        logger.info("  远端短 SHA: %s", remote_sha)

        if editor.extract_short_sha(current_version, vcs.short_sha_length) == remote_sha:
            logger.info("  已是最新（%s），PKGBUILD 未修改", current_version)
            return True

        # 沿用旧版本前缀（r<count>. 或日期），只替换短 SHA
        new_version = editor.build_vcs_pkgver(
            current_version, remote_sha, vcs.short_sha_length
        )
        logger.info("  版本更新: %s → %s", current_version, new_version)
        editor.update_pkgver(new_version)
        # AUR 惯例：新 pkgver 重置 pkgrel 为 1
        editor.update_pkgrel(1)
        editor.save()
        logger.info("  包 %s 更新完成!", package_name)
        return True

    @staticmethod
    def _field_arch(arch_value: str) -> str | None:
        """PKGBUILD 字段的架构后缀：``any`` 用非架构特定字段（``source=()``），返回 None。"""
        return None if arch_value == ArchEnum.ANY.value else arch_value

    @staticmethod
    def _has_multi_source(
        editor: PKGBUILDEditor, supported_archs: list[ArchEnum]
    ) -> bool:
        """任一受支持架构在 PKGBUILD 中声明了多个远程源条目时返回 True。"""
        pkgver = editor.get_pkgver()
        pkgrel = editor.get_pkgrel()
        for arch in supported_archs:
            field_arch = PackageUpdater._field_arch(arch.value)
            try:
                remotes = editor.get_remote_source_urls(
                    arch=field_arch, pkgver=pkgver, pkgrel=pkgrel
                )
            except ValueError:
                entries = editor.get_source_entries(arch=field_arch)
                return len(entries) > 1
            if len(remotes) > 1:
                return True
        return False

    async def _resolve_multi_source_checksums(
        self,
        editor: PKGBUILDEditor,
        parsed: ParsedPackage,
        supported_archs: list[ArchEnum],
        package_name: str,
        new_version: str,
        hash_algorithm: str,
        verify_only: bool = False,
    ) -> tuple[dict[str, list[str]], bool]:
        """为多远程源架构计算全部条目的校验和数组（与 ``source_<arch>`` 下标对齐）。

        - 展开 PKGBUILD 顶层变量及 ``pkgver`` / ``pkgrel`` / ``CARCH``；
        - 若某条目展开后与 ``parsed.urls[arch]`` 一致且服务端已提供生效算法哈希，直接复用；
        - 其余远程条目经 ``self.downloader.download_all`` 并行下载并本地计算；
        - 本地源条目（若混排在同一数组）保留原有校验和。
        """
        download_dir = self.pkgbuild_root / "downloads"
        result_lists: dict[str, list[str]] = {}
        downloads: dict[str, tuple[str, Path]] = {}
        pending: dict[str, tuple[str, int]] = {}

        for arch in supported_archs:
            arch_value = arch.value
            field_arch = self._field_arch(arch_value)
            entries = editor.get_source_entries(arch=field_arch)
            existing_sums = editor.get_checksums(
                arch=field_arch, hash_algorithm=hash_algorithm
            )
            checksum_list = [
                existing_sums[i] if i < len(existing_sums) else ""
                for i in range(len(entries))
            ]
            result_lists[arch_value] = checksum_list

            try:
                remotes = editor.get_remote_source_urls(
                    arch=field_arch, pkgver=new_version, pkgrel=1
                )
            except ValueError as e:
                logger.error("  %s 架构解析多源 URL 失败: %s", arch_value, e)
                if not verify_only:
                    return {}, False
                continue

            server_url = parsed.urls.get(arch_value)
            server_hash = parsed.hashes.get(arch_value, {}).get(hash_algorithm)
            for idx, url in remotes:
                if server_hash and server_url and url == server_url:
                    checksum_list[idx] = server_hash
                    continue
                key = f"{arch_value}#{idx}"
                filename = generate_download_filename(
                    f"{package_name}-{idx}",
                    new_version,
                    arch_value,
                    url,
                    default_extension=".deb",
                )
                downloads[key] = (url, download_dir / filename)
                pending[key] = (arch_value, idx)

        if downloads:
            download_results = await self.downloader.download_all(downloads)
            failed_keys: list[str] = []
            for key, dl_result in download_results.items():
                arch_value, idx = pending[key]
                if not dl_result.success or dl_result.file_path is None:
                    msg = dl_result.error or "文件路径为空"
                    if verify_only:
                        logger.warning("  %s 源 #%d 下载失败: %s", arch_value, idx, msg)
                    else:
                        logger.error("  %s 源 #%d 下载失败: %s", arch_value, idx, msg)
                        failed_keys.append(key)
                    continue
                checksum = await self._calculate_checksum(
                    dl_result.file_path, hash_algorithm
                )
                result_lists[arch_value][idx] = checksum
            if failed_keys and not verify_only:
                return {}, False

        if not verify_only:
            for arch_value, sums in result_lists.items():
                if not sums or any(not s for s in sums):
                    logger.error("  %s 架构存在未取得校验和的源条目", arch_value)
                    return {}, False

        return result_lists, True

    def _diff_checksum_lists(
        self,
        editor: PKGBUILDEditor,
        supported_archs: list[ArchEnum],
        new_checksums: dict[str, list[str]],
        hash_algorithm: str,
    ) -> list[str]:
        """比较校验和数组与 PKGBUILD 现值，返回发生变化的架构。"""
        changed: list[str] = []
        for arch in supported_archs:
            new_list = new_checksums.get(arch.value)
            if new_list is None:
                continue
            current_list = editor.get_checksums(
                arch=self._field_arch(arch.value), hash_algorithm=hash_algorithm
            )
            if current_list == new_list:
                logger.info("  %s 架构的文件哈希未变化", arch.value)
                continue
            logger.info("  检测到 %s 架构的文件哈希已变化", arch.value)
            changed.append(arch.value)
        return changed

    def _diff_checksums(
        self,
        editor: PKGBUILDEditor,
        supported_archs: list[ArchEnum],
        new_checksums: dict[str, str],
        hash_algorithm: str,
    ) -> list[str]:
        """比较取得的校验和与 PKGBUILD 现值，返回发生变化的架构。

        PKGBUILD 无现值的架构无法比较，只告警不参与判定。本方法只记录结论，
        是否写盘由调用方按版本路径决定。
        """
        changed: list[str] = []
        for arch in supported_archs:
            new_checksum = new_checksums.get(arch.value)
            if new_checksum is None:
                continue
            current_checksum = editor.get_checksum(
                arch=self._field_arch(arch.value), hash_algorithm=hash_algorithm
            )
            if not current_checksum:
                logger.warning("  无法获取 %s 架构的当前哈希值", arch.value)
                continue
            if current_checksum == new_checksum:
                logger.info("  %s 架构的文件哈希未变化", arch.value)
                continue
            logger.info("  检测到 %s 架构的文件哈希已变化", arch.value)
            changed.append(arch.value)
        return changed

    async def _handle_version_not_newer(
        self,
        package_name: str,
        new_version: str,
        current_version: str,
        version_comparison: int,
        editor: PKGBUILDEditor,
        parsed: ParsedPackage,
        supported_archs: list[ArchEnum],
        hash_algorithm: str,
    ) -> bool:
        """
        处理版本不更新的情况（当前版本 >= 新版本）

        复用 update_package 已创建的 editor，避免重复加载 PKGBUILD。
        两种场景：
        1. 当前版本 > 新版本（version_comparison < 0）：版本降级，用取得的校验和
           判定上游文件是否变化，不写 PKGBUILD。返回 True 仅在拿到校验和时。
        2. 当前版本 = 新版本（version_comparison == 0）：比较取得的校验和与 PKGBUILD
           现值，若发生变化则自增 pkgrel 并写入新校验和，PKGBUILD 仍会被更新。

        两条路径都走 ``_get_checksums`` 的默认取数规则（有值即用、无值下载）：校验和
        与同一快照的 version/urls 绑定且每轮采集重算，采用它与同轮下载结果在判定上
        等价，强制下载只会让境外 CI 重付一次取数成本。

        Args:
            editor: update_package 已创建好的 PKGBUILDEditor，函数结束时不会
                自动 save——只在哈希发生变化时由本方法显式 save。
        """
        is_multi = self._has_multi_source(editor, supported_archs)

        if version_comparison < 0:
            # 当前版本 > 新版本：版本降级
            logger.info(
                "  跳过更新: 新版本 %s 低于当前版本 %s", new_version, current_version
            )
            logger.info("  说明: 当前包版本较新，无需降级")

            logger.info("  注意: 将校验远端文件...")
            if is_multi:
                multi_sums, _ = await self._resolve_multi_source_checksums(
                    editor,
                    parsed,
                    supported_archs,
                    package_name,
                    new_version,
                    hash_algorithm,
                    verify_only=True,
                )
                if not any(any(s for s in sums) for sums in multi_sums.values()):
                    logger.error("  错误: 降级校验失败，所有架构均未拿到校验和")
                    return False
                self._diff_checksum_lists(
                    editor, supported_archs, multi_sums, hash_algorithm
                )
            else:
                checksums, _ = await self._get_checksums(
                    parsed,
                    supported_archs,
                    package_name,
                    new_version,
                    hash_algorithm,
                    verify_only=True,
                )
                if not checksums:
                    logger.error("  错误: 降级校验失败，所有架构均未拿到校验和")
                    return False
                self._diff_checksums(editor, supported_archs, checksums, hash_algorithm)
            logger.info("  包 %s 验证完成（未更新 PKGBUILD）", package_name)
            return True

        # 当前版本 = 新版本：检查哈希变化
        logger.info("  版本未变化，检查文件哈希是否变化...")

        if is_multi:
            multi_sums, success = await self._resolve_multi_source_checksums(
                editor,
                parsed,
                supported_archs,
                package_name,
                new_version,
                hash_algorithm,
            )
            if not success:
                return False
            if not self._diff_checksum_lists(
                editor, supported_archs, multi_sums, hash_algorithm
            ):
                logger.info("  所有架构的文件哈希均未变化，无需更新")
                return True
            current_pkgrel = editor.get_pkgrel()
            new_pkgrel = current_pkgrel + 1
            logger.info("  pkgrel: %d → %d", current_pkgrel, new_pkgrel)
            editor.update_pkgrel(new_pkgrel)
            for arch_value, sums in multi_sums.items():
                editor.update_checksums(
                    sums, hash_algorithm, arch=self._field_arch(arch_value)
                )
            editor.save()
            logger.info("  包 %s 的 pkgrel 已更新（版本未变但哈希已变）", package_name)
            return True

        new_checksums, success = await self._get_checksums(
            parsed,
            supported_archs,
            package_name,
            new_version,
            hash_algorithm,
        )
        if not success:
            return False

        if not self._diff_checksums(
            editor, supported_archs, new_checksums, hash_algorithm
        ):
            logger.info("  所有架构的文件哈希均未变化，无需更新")
            return True

        # 哈希已变化，自增 pkgrel
        logger.info("  文件哈希已变化，更新 pkgrel 和校验和...")
        current_pkgrel = editor.get_pkgrel()
        new_pkgrel = current_pkgrel + 1
        logger.info("  pkgrel: %d → %d", current_pkgrel, new_pkgrel)

        editor.update_pkgrel(new_pkgrel)

        # 更新校验和（不更新 source URL，因为版本未变）
        for arch_value, checksum in new_checksums.items():
            editor.update_checksum(
                checksum, hash_algorithm, arch=self._field_arch(arch_value)
            )

        editor.save()
        logger.info("  包 %s 的 pkgrel 已更新（版本未变但哈希已变）", package_name)
        return True

    async def _handle_version_update(
        self,
        package_name: str,
        new_version: str,
        editor: PKGBUILDEditor,
        parsed: ParsedPackage,
        supported_archs: list[ArchEnum],
        package_config: PackageConfig,
        hash_algorithm: str,
    ) -> bool:
        """
        处理版本更新流程（new_version > current_version）。

        步骤：
        1. 按 download_urls（缺失退回 urls）下载各架构安装包并本地计算校验和
        2. 若 update_source_url=True，用 parsed.urls 写入 PKGBUILD source 字段
        3. 更新 PKGBUILD：pkgver、pkgrel=1、source、checksum
        4. save 写入磁盘
        """
        logger.info("  3. 下载安装包并计算校验和...")
        logger.info("  支持的架构: %s", [arch.value for arch in supported_archs])

        if self._has_multi_source(editor, supported_archs):
            multi_sums, success = await self._resolve_multi_source_checksums(
                editor,
                parsed,
                supported_archs,
                package_name,
                new_version,
                hash_algorithm,
            )
            if not success:
                return False
            logger.info("  4. 更新 PKGBUILD 版本和校验和...")
            editor.update_pkgver(new_version)
            editor.update_pkgrel(1)
            for arch_value, sums in multi_sums.items():
                editor.update_checksums(
                    sums, hash_algorithm, arch=self._field_arch(arch_value)
                )
            editor.save()
            logger.info("  5. PKGBUILD 已更新")
            logger.info("包 %s 更新完成!", package_name)
            return True

        # 下载安装包并计算校验和
        checksums, success = await self._get_checksums(
            parsed,
            supported_archs,
            package_name,
            new_version,
            hash_algorithm,
        )
        if not success:
            return False

        # 更新 PKGBUILD
        logger.info("  4. 更新 PKGBUILD 版本和校验和...")
        editor.update_pkgver(new_version)
        # AUR 惯例：新 pkgver 重置 pkgrel 为 1
        editor.update_pkgrel(1)

        # 更新 source 和校验和；ANY 架构用非架构特定字段，其余用架构特定字段
        for arch_value, checksum in checksums.items():
            field_arch = self._field_arch(arch_value)
            if package_config.update_source_url:
                source_url = parsed.urls.get(arch_value)
                if source_url:
                    editor.update_source(source_url, arch=field_arch)
                else:
                    logger.warning("  API urls 中无 %s 架构的 URL", arch_value)
            editor.update_checksum(checksum, hash_algorithm, arch=field_arch)

        editor.save()
        logger.info("  5. PKGBUILD 已更新")

        logger.info("包 %s 更新完成!", package_name)
        return True

    async def _calculate_checksum(self, file_path: Path, hash_algorithm: str) -> str:
        """计算文件校验和"""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            partial(calculate_file_hash, file_path, hash_algorithm),
        )

    async def update_all_packages(self) -> UpdateSummary:
        """
        并行更新所有配置的包

        所有包同时进入更新流程，每个包的多个架构并行下载
        """
        # 过滤出启用的包
        enabled_packages = {
            name: config
            for name, config in self.config.packages.items()
            if config.enable
        }
        disabled_packages = [
            name for name, config in self.config.packages.items() if not config.enable
        ]

        logger.info(
            "开始更新所有包（共 %d 个启用，%d 个禁用）...",
            len(enabled_packages),
            len(disabled_packages),
        )

        if disabled_packages:
            logger.info("  已跳过禁用的包: %s", ", ".join(disabled_packages))

        # 预检查 PKGBUILD 文件是否存在
        valid_packages = {}
        missing_pkgbuild_packages = []

        for package_name, package_config in enabled_packages.items():
            if not self._check_pkgbuild_exists(package_config):
                missing_pkgbuild_packages.append(package_name)
            else:
                valid_packages[package_name] = package_config

        if missing_pkgbuild_packages:
            logger.info(
                "  已跳过 PKGBUILD 文件不存在的包: %s",
                ", ".join(missing_pkgbuild_packages),
            )

        if not valid_packages:
            logger.info("\n没有可更新的包")
            return UpdateSummary(0)

        state = _RunState()
        succeeded, total_count = await self._run_updates(valid_packages, state)
        return UpdateSummary(
            total_count, succeeded=succeeded, failures=state.failures
        )

    def _is_package_updatable(
        self, package_name: str, package_config: PackageConfig
    ) -> tuple[bool, str | None]:
        """
        检查包是否可更新

        Args:
            package_name: 包名
            package_config: 包配置

        Returns:
            (是否可更新, 跳过原因)
        """
        if not package_config.enable:
            return False, f"包 '{package_name}' 已禁用"

        if not self._check_pkgbuild_exists(package_config):
            return False, f"包 '{package_name}' PKGBUILD 文件不存在"

        return True, None

    async def _run_updates(
        self,
        valid_packages: dict[str, PackageConfig],
        state: _RunState | None = None,
    ) -> tuple[list[str], int]:
        """并行更新 valid_packages 中的包，返回 (成功包名列表, 总数)。

        ``update_package`` 内部已捕获 ``Exception`` 并转 ``False``，能逃逸到
        TaskGroup 的只剩取消等 ``BaseException``——由其保证取消语义正确传播并
        连带取消兄弟任务，而不是像 ``gather(return_exceptions=True)`` 那样吞掉。
        """
        run_state = state if state is not None else _RunState()
        async with asyncio.TaskGroup() as tg:
            tasks: dict[str, asyncio.Task[bool]] = {
                name: tg.create_task(
                    self.update_package(
                        name,
                        config,
                        failure_sink=partial(run_state.record, name),
                    )
                )
                for name, config in valid_packages.items()
            }
        succeeded = [name for name, task in tasks.items() if task.result() is True]
        logger.info("")
        logger.info("更新完成: %d/%d 个包更新成功", len(succeeded), len(tasks))
        if run_state.failures:
            logger.warning("以下包更新失败（其余包已独立处理）:")
            for pkg_name, reason in sorted(run_state.failures.items()):
                logger.warning("  - %s: %s", pkg_name, reason)
        return succeeded, len(tasks)

    async def update_packages(self, package_names: list[str]) -> UpdateSummary:
        """
        更新指定的包列表

        Args:
            package_names: 包名列表
        """
        if not package_names:
            return UpdateSummary(0)

        # 验证和过滤包
        valid_packages: dict[str, PackageConfig] = {}
        invalid_packages: list[str] = []
        skip_reasons: list[str] = []

        for package_name in package_names:
            if package_name not in self.config.packages:
                invalid_packages.append(package_name)
                continue

            package_config = self.config.packages[package_name]
            is_updatable, skip_reason = self._is_package_updatable(
                package_name, package_config
            )

            if is_updatable:
                valid_packages[package_name] = package_config
            elif skip_reason:
                skip_reasons.append(skip_reason)

        # 输出跳过的包
        if invalid_packages:
            logger.error("以下包不在配置中: %s", ", ".join(invalid_packages))

        for reason in skip_reasons:
            logger.info("  跳过: %s", reason)

        if not valid_packages:
            return UpdateSummary(0, invalid=invalid_packages)

        # 并行更新包
        logger.info("开始更新 %d 个包...", len(valid_packages))

        state = _RunState()
        succeeded, total_count = await self._run_updates(valid_packages, state)
        return UpdateSummary(
            total_count,
            succeeded=succeeded,
            invalid=invalid_packages,
            failures=state.failures,
        )

    def list_available_packages(self) -> None:
        """列出所有可用的包"""
        logger.info("可用的包:")
        for package_name, package_config in self.config.packages.items():
            status = "启用" if package_config.enable else "禁用"
            logger.info("  - %s [%s]", package_name, status)
