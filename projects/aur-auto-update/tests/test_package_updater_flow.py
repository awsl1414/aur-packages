"""非 VCS 包更新全流程离线测试：版本来源 → 下载 → PKGBUILD 改写。

用内联的最小 PKGBUILD 与桩替换两个外部副作用（metadata 请求、aria2c 下载），
走完整的 ``PackageUpdater.update_package``，断言 pkgver/pkgrel/source_<arch>/
b2sums 的实际改写结果。全程不触网、不启动 aria2c。

不读仓库真实的 ``config.yaml`` 与 ``packages/*/PKGBUILD``：真实配置会随包版本
漂移，把断言绑死在当前上游版本上。这里固定输入、只验证链路行为，包与真实
``packages.toml`` 的一致性由 ``aur-metadata`` 侧的 ``test_collect_pipeline.py``
负责。校验和由真实 ``calculate_file_hash`` 对桩写入的字节计算后比对。
"""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from aur_auto_update.config import ConfigLoader, PackageConfig
from aur_auto_update.fetcher import Fetcher
from aur_auto_update.parsers.api_parser import ApiParser, ParsedPackage
from aur_auto_update.services.github_release_service import GithubReleaseService
from aur_auto_update.services.package_updater import PackageUpdater
from aur_auto_update.services.package_version_provider import PackageVersionProvider
from aur_auto_update.utils.downloader import Downloader, DownloadResult
from aur_auto_update.utils.hash import calculate_file_hash

_QINGJIAN_V0_5_URL = (
    "https://github.com/qingjian-team/qingjian/releases/download/v0.5.0/"
    "qingjian-0.5.0-linux-x86_64.tar.gz"
)

_QINGJIAN_PKGBUILD = """\
pkgname=qingjian-fcitx5-bin
pkgver=0.4.0
pkgrel=3
arch=('x86_64')
source=("launcher.sh")
source_x86_64=("https://example.invalid/old/qingjian-0.4.0-linux-x86_64.tar.gz")
b2sums=('0000')
b2sums_x86_64=('1111')
"""

_SOLOMD_PKGBUILD = """\
pkgname=solomd
pkgver=5.4.8
pkgrel=2
arch=('x86_64' 'aarch64')
source=("LICENSE::https://raw.githubusercontent.com/zhitongblog/solomd/main/LICENSE")
source_x86_64=("https://example.invalid/old/SoloMD_5.4.8_amd64.deb")
source_aarch64=("https://example.invalid/old/SoloMD_5.4.8_arm64.deb")
b2sums=('cccc')
b2sums_x86_64=('dddd')
b2sums_aarch64=('eeee')
"""


_MM3A_PKGBUILD = """\
pkgname=mm3a-studio-bin
pkgver=1.0.0
pkgrel=1
arch=('x86_64' 'aarch64')
noextract=(
    "MM3A-Studio-v${pkgver}-x86_64.pkg.tar.zst"
    "MM3A-Studio-v${pkgver}-aarch64.pkg.tar.zst"
)
source_x86_64=("MM3A-Studio-v${pkgver}-x86_64.pkg.tar.zst::https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0/MM3A-Studio-v1.0.0-x86_64.pkg.tar.zst")
source_aarch64=("MM3A-Studio-v${pkgver}-aarch64.pkg.tar.zst::https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0/MM3A-Studio-v1.0.0-aarch64.pkg.tar.zst")
b2sums_x86_64=('SKIP')
b2sums_aarch64=('SKIP')
"""

_MM3A_PRE_PKGBUILD = """\
pkgname=mm3a-studio-pre-bin
pkgver=1.0.0_beta.1
pkgrel=1
arch=('x86_64' 'aarch64')
noextract=(
    "${pkgname}-v${pkgver}-${pkgrel}-x86_64.pkg.tar.zst"
    "${pkgname}-v${pkgver}-${pkgrel}-aarch64.pkg.tar.zst"
)
source_x86_64=("${pkgname}-v${pkgver}-${pkgrel}-x86_64.pkg.tar.zst::https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0-beta.1/MM3A-Studio-v1.0.0-beta.1-x86_64.pkg.tar.zst")
source_aarch64=("${pkgname}-v${pkgver}-${pkgrel}-aarch64.pkg.tar.zst::https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0-beta.1/MM3A-Studio-v1.0.0-beta.1-aarch64.pkg.tar.zst")
b2sums_x86_64=('SKIP')
b2sums_aarch64=('SKIP')
"""


class _FakeDownloader:
    """桩下载器：按架构写入确定的字节，记录请求 URL；不启动 aria2c。

    ``fail=True`` 模拟 aria2c 下载失败（返回 success=False、无文件路径）。
    """

    def __init__(self, payload: bytes = b"release-bytes", fail: bool = False) -> None:
        self._payload = payload
        self._fail = fail
        self.requested_urls: dict[str, str] = {}

    async def download_all(
        self, downloads: dict[str, tuple[str, Path]]
    ) -> dict[str, DownloadResult]:
        results: dict[str, DownloadResult] = {}
        for arch, (url, dest) in downloads.items():
            self.requested_urls[arch] = url
            if self._fail:
                results[arch] = DownloadResult(success=False, error="aria2c 失败")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(self._payload)
            results[arch] = DownloadResult(success=True, file_path=dest)
        return results

    def as_downloader(self) -> Downloader:
        return cast(Downloader, self)

    def expected_checksum(self) -> str:
        """桩写入内容在 b2 算法下的真实校验和（与 _calculate_checksum 同源）"""
        return hashlib.blake2b(self._payload).hexdigest()


class _FakeFetcher:
    """桩 Fetcher：metadata 请求返回预设文本（None 模拟失败）

    只实现 ``version_provider`` 会用到的 ``fetch_text``；非 VCS 包不经过
    ``fetch_head``，故不实现。
    """

    def __init__(self, text: str | None) -> None:
        self._text = text
        self.calls: list[str] = []

    async def fetch_text(
        self, url: str, headers: dict[str, str] | None = None
    ) -> str | None:
        self.calls.append(url)
        return self._text


class _FakeGithub:
    """桩 GitHub 回退：返回预设 ParsedPackage"""

    def __init__(self, parsed: ParsedPackage | None = None) -> None:
        self._parsed = parsed

    async def fetch(self, package_config: PackageConfig) -> ParsedPackage | None:
        return self._parsed


def _metadata_body(
    version: str,
    urls: dict[str, str],
    download_urls: dict[str, str] | None = None,
    hashes: dict[str, dict[str, str]] | None = None,
    hashes_expected: bool | None = None,
) -> str:
    """构造 metadata API 的成功响应。

    ``download_urls`` 缺省为 urls（无鉴权源时两者一致）；传 ``{}`` 模拟 refresh
    路径不提供实时链接、消费方回退 urls 的场景。``hashes`` 缺省为 null，模拟
    服务端未计算校验和（包未声明 ``compute_hashes``）。``hashes_expected`` 为
    None 时不写该字段，模拟旧服务端。
    """
    data: dict[str, Any] = {
        "name": "pkg",
        "version": version,
        "urls": urls,
        "download_urls": urls if download_urls is None else download_urls,
        "hashes": hashes,
    }
    if hashes_expected is not None:
        data["hashes_expected"] = hashes_expected
    return json.dumps({"code": 0, "message": "ok", "data": data})


def _updater(
    tmp_path: Path,
    metadata_text: str | None,
    *,
    downloader_fail: bool = False,
) -> tuple[PackageUpdater, _FakeDownloader]:
    """装配 PackageUpdater：绕开 __init__（依赖 aria2c），注入桩 fetcher/downloader。"""
    updater = object.__new__(PackageUpdater)
    updater.pkgbuild_root = tmp_path
    downloader = _FakeDownloader(fail=downloader_fail)
    updater.downloader = downloader.as_downloader()
    fetcher = cast(Fetcher, _FakeFetcher(metadata_text))
    updater.fetcher = fetcher
    updater.version_provider = PackageVersionProvider(
        fetcher,
        ApiParser(),
        cast(GithubReleaseService, _FakeGithub()),
    )
    updater.config = _config_for()
    return updater, downloader


def _config_for() -> ConfigLoader:
    """最小 ConfigLoader：只有 settings.api.base_url 与 hash_algorithm 被实际读取"""
    settings = SimpleNamespace(
        api=SimpleNamespace(base_url="https://metadata.test/api/v1/packages"),
        hash_algorithm="b2",
    )
    return cast(
        ConfigLoader,
        SimpleNamespace(settings=settings, packages={}),
    )


def _write_pkgbuild(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "PKGBUILD"
    path.write_text(body, encoding="utf-8")
    return path


def _qingjian_config() -> PackageConfig:
    return PackageConfig(
        name="qingjian",
        pkgbuild="PKGBUILD",
        arch=["x86_64"],
        update_source_url=True,
    )


# ── 版本更新：pkgver/pkgrel/source/校验和全量改写 ────────────────────────────


async def test_version_bump_rewrites_pkgver_source_and_checksum(
    tmp_path: Path,
) -> None:
    """0.4.0 → 0.5.0：pkgver 更新、pkgrel 从 3 重置为 1、source_x86_64 换成新
    URL、b2sums_x86_64 写入真实下载内容的校验和，本地源条目保持不动"""
    pkgbuild = _write_pkgbuild(tmp_path, _QINGJIAN_PKGBUILD)
    updater, downloader = _updater(
        tmp_path,
        _metadata_body("0.5.0", {"x86_64": _QINGJIAN_V0_5_URL}),
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is True

    content = pkgbuild.read_text(encoding="utf-8")
    assert "pkgver=0.5.0" in content
    assert "pkgrel=1" in content  # 新版本重置 pkgrel，而非沿用旧值 3
    assert f'source_x86_64=("{_QINGJIAN_V0_5_URL}")' in content
    assert f"b2sums_x86_64=('{downloader.expected_checksum()}')" in content
    # 本地源条目不被远程 URL 覆盖
    assert 'source=("launcher.sh")' in content
    # 下载请求用的就是 metadata 给出的原始链接（无 download_urls 时回退 urls）
    assert downloader.requested_urls == {"x86_64": _QINGJIAN_V0_5_URL}


async def test_version_bump_multiarche_updates_each_arch(tmp_path: Path) -> None:
    """双架构包：两个 source_<arch> 与 b2sums_<arch> 各自独立更新，逐架构下载"""
    pkgbuild = _write_pkgbuild(tmp_path, _SOLOMD_PKGBUILD)
    x64 = (
        "https://github.com/zhitongblog/solomd/releases/download/v5.4.9/"
        "SoloMD_5.4.9_amd64.deb"
    )
    arm = (
        "https://github.com/zhitongblog/solomd/releases/download/v5.4.9/"
        "SoloMD_5.4.9_arm64.deb"
    )
    config = PackageConfig(
        name="solomd", pkgbuild="PKGBUILD", arch=["x86_64", "aarch64"]
    )
    updater, downloader = _updater(
        tmp_path, _metadata_body("5.4.9", {"x86_64": x64, "aarch64": arm})
    )

    assert await updater.update_package("solomd", config) is True

    content = pkgbuild.read_text(encoding="utf-8")
    assert "pkgver=5.4.9" in content
    assert "pkgrel=1" in content  # 新版本重置 pkgrel，而非沿用旧值 2
    assert f'source_x86_64=("{x64}")' in content
    assert f'source_aarch64=("{arm}")' in content
    assert set(downloader.requested_urls) == {"x86_64", "aarch64"}
    checksum = downloader.expected_checksum()
    assert f"b2sums_x86_64=('{checksum}')" in content
    assert f"b2sums_aarch64=('{checksum}')" in content
    # LICENSE 的别名条目不被改动
    assert "LICENSE::https://raw.githubusercontent.com" in content


# ── 版本不变：只按哈希变化决定是否自增 pkgrel ─────────────────────────────────


async def test_same_version_unchanged_hash_leaves_pkgbuild(
    tmp_path: Path,
) -> None:
    """版本相同且下载内容哈希与 PKGBUILD 一致 → 不写盘（内容逐字节不变）"""
    checksum = _FakeDownloader().expected_checksum()
    body = _QINGJIAN_PKGBUILD.replace("1111", checksum)
    pkgbuild = _write_pkgbuild(tmp_path, body)
    updater, _downloader = _updater(
        tmp_path,
        _metadata_body("0.4.0", {"x86_64": _QINGJIAN_V0_5_URL}),
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is True
    assert pkgbuild.read_text(encoding="utf-8") == body


async def test_same_version_changed_hash_bumps_pkgrel(tmp_path: Path) -> None:
    """版本相同但下载内容哈希变了（上游原地覆盖）→ pkgrel 从 3 增至 4 并写入新校验和"""
    pkgbuild = _write_pkgbuild(tmp_path, _QINGJIAN_PKGBUILD)
    updater, downloader = _updater(
        tmp_path,
        _metadata_body("0.4.0", {"x86_64": _QINGJIAN_V0_5_URL}),
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is True

    content = pkgbuild.read_text(encoding="utf-8")
    assert "pkgver=0.4.0" in content  # 版本未变
    assert "pkgrel=4" in content  # 哈希变化自增
    assert f"b2sums_x86_64=('{downloader.expected_checksum()}')" in content
    # 版本未变时不改 source
    assert "qingjian-0.4.0-linux-x86_64.tar.gz" in content


# ── 失败路径：不写坏 PKGBUILD ─────────────────────────────────────────────────


async def test_metadata_failure_returns_false_without_touching_pkgbuild(
    tmp_path: Path,
) -> None:
    """metadata 不可用且未配置 GitHub 回退 → 返回 False，PKGBUILD 原样保留"""
    pkgbuild = _write_pkgbuild(tmp_path, _QINGJIAN_PKGBUILD)
    updater, downloader = _updater(tmp_path, None)

    assert await updater.update_package("qingjian", _qingjian_config()) is False
    assert pkgbuild.read_text(encoding="utf-8") == _QINGJIAN_PKGBUILD
    assert downloader.requested_urls == {}


async def test_download_failure_returns_false_without_touching_pkgbuild(
    tmp_path: Path,
) -> None:
    """版本源正常但下载失败 → 返回 False，PKGBUILD 不被改写（无校验和可写）"""
    pkgbuild = _write_pkgbuild(tmp_path, _QINGJIAN_PKGBUILD)
    updater, downloader = _updater(
        tmp_path,
        _metadata_body("0.5.0", {"x86_64": _QINGJIAN_V0_5_URL}),
        downloader_fail=True,
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is False
    assert pkgbuild.read_text(encoding="utf-8") == _QINGJIAN_PKGBUILD
    assert downloader.requested_urls == {"x86_64": _QINGJIAN_V0_5_URL}


async def test_missing_pkgbuild_returns_false(tmp_path: Path) -> None:
    """PKGBUILD 不存在 → 返回 False，不发起下载"""
    config = _qingjian_config()
    updater, downloader = _updater(
        tmp_path, _metadata_body("0.5.0", {"x86_64": _QINGJIAN_V0_5_URL})
    )

    assert await updater.update_package("qingjian", config) is False
    assert downloader.requested_urls == {}


# ── 校验和来源一致性 ──────────────────────────────────────────────────────────


def test_expected_checksum_matches_production_hash_path(tmp_path: Path) -> None:
    """桩下载器写入的字节经真实 calculate_file_hash 计算，与期望值一致。

    确认上面断言的校验和不是手写常量，而是与生产路径同源。
    """
    dest = tmp_path / "payload.bin"
    dest.write_bytes(b"release-bytes")
    assert calculate_file_hash(dest, "b2") == _FakeDownloader().expected_checksum()


# ── 部分包失败隔离：不阻断其他包更新，汇总准确记录成败 ──────────────────────────


async def test_partial_failure_does_not_block_other_packages(tmp_path: Path) -> None:
    """一个包 metadata 失败，另一包照常完成 PKGBUILD 改写；summary 准确记录成败。"""
    pkg_good = tmp_path / "packages" / "solomd" / "PKGBUILD"
    pkg_bad = tmp_path / "packages" / "qingjian" / "PKGBUILD"
    pkg_good.parent.mkdir(parents=True)
    pkg_bad.parent.mkdir(parents=True)
    pkg_good.write_text(_SOLOMD_PKGBUILD, encoding="utf-8")
    pkg_bad.write_text(_QINGJIAN_PKGBUILD, encoding="utf-8")

    responses = {
        "https://metadata.test/api/v1/packages/solomd": _metadata_body(
            "5.5.0",
            {
                "x86_64": "https://example.invalid/solomd_5.5.0_amd64.deb",
                "aarch64": "https://example.invalid/solomd_5.5.0_arm64.deb",
            },
        ),
        "https://metadata.test/api/v1/packages/qingjian": None,
    }

    class _PerUrlFetcher:
        async def fetch_text(
            self, url: str, headers: dict[str, str] | None = None
        ) -> str | None:
            return responses.get(url)

    updater = object.__new__(PackageUpdater)
    updater.pkgbuild_root = tmp_path
    downloader = _FakeDownloader()
    updater.downloader = downloader.as_downloader()
    fetcher = cast(Fetcher, _PerUrlFetcher())
    updater.fetcher = fetcher
    updater.version_provider = PackageVersionProvider(
        fetcher,
        ApiParser(),
        cast(GithubReleaseService, _FakeGithub()),
    )
    updater.config = cast(
        ConfigLoader,
        SimpleNamespace(
            settings=SimpleNamespace(
                api=SimpleNamespace(base_url="https://metadata.test/api/v1/packages"),
                hash_algorithm="b2",
            ),
            packages={
                "solomd": PackageConfig(
                    name="solomd",
                    pkgbuild="packages/solomd/PKGBUILD",
                    arch=["x86_64", "aarch64"],
                    update_source_url=True,
                ),
                "qingjian-fcitx5-bin": PackageConfig(
                    name="qingjian",
                    pkgbuild="packages/qingjian/PKGBUILD",
                    arch=["x86_64"],
                    update_source_url=True,
                ),
            },
        ),
    )

    summary = await updater.update_all_packages()

    assert summary.total == 2
    assert summary.succeeded == ["solomd"]
    assert list(summary.failures) == ["qingjian-fcitx5-bin"]
    assert summary.failed is True
    # 成功包的 PKGBUILD 已写入新版本；失败包的 PKGBUILD 原样未动
    assert "pkgver=5.5.0" in pkg_good.read_text(encoding="utf-8")
    assert pkg_bad.read_text(encoding="utf-8") == _QINGJIAN_PKGBUILD


# ── 服务端校验和：逐包决定计算位置 ──────────────────────────────────────────


async def test_server_hashes_skip_download_and_write_pkgbuild(tmp_path: Path) -> None:
    """metadata 提供了生效算法 → 不下载安装包，直接用服务端值改写 PKGBUILD

    这是逐包分流的意义：上游在国内的包由 metadata 计算，境外 CI 不再下载。
    """
    pkgbuild = _write_pkgbuild(tmp_path, _SOLOMD_PKGBUILD)
    x64 = "https://example.invalid/solomd_5.5.0_amd64.deb"
    arm = "https://example.invalid/solomd_5.5.0_arm64.deb"
    server_hashes = {"x86_64": {"b2": "srv-b2-x"}, "aarch64": {"b2": "srv-b2-a"}}
    updater, downloader = _updater(
        tmp_path, _metadata_body("5.5.0", {"x86_64": x64, "aarch64": arm}, hashes=server_hashes)
    )
    config = PackageConfig(
        name="solomd", pkgbuild="PKGBUILD", arch=["x86_64", "aarch64"]
    )

    assert await updater.update_package("solomd", config) is True

    content = pkgbuild.read_text(encoding="utf-8")
    assert "pkgver=5.5.0" in content
    assert f'source_x86_64=("{x64}")' in content
    assert f'source_aarch64=("{arm}")' in content
    assert "b2sums_x86_64=('srv-b2-x')" in content
    assert "b2sums_aarch64=('srv-b2-a')" in content
    assert downloader.requested_urls == {}


async def test_server_hashes_missing_arch_downloads_only_that_arch(
    tmp_path: Path,
) -> None:
    """服务端只覆盖部分架构 → 只为缺失架构下载，覆盖架构用服务端值"""
    pkgbuild = _write_pkgbuild(tmp_path, _SOLOMD_PKGBUILD)
    x64 = "https://example.invalid/solomd_5.5.0_amd64.deb"
    arm = "https://example.invalid/solomd_5.5.0_arm64.deb"
    updater, downloader = _updater(
        tmp_path,
        _metadata_body(
            "5.5.0",
            {"x86_64": x64, "aarch64": arm},
            hashes={"x86_64": {"b2": "srv-b2-x"}},
        ),
    )
    config = PackageConfig(
        name="solomd", pkgbuild="PKGBUILD", arch=["x86_64", "aarch64"]
    )

    assert await updater.update_package("solomd", config) is True

    content = pkgbuild.read_text(encoding="utf-8")
    local = downloader.expected_checksum()
    assert "b2sums_x86_64=('srv-b2-x')" in content
    assert f"b2sums_aarch64=('{local}')" in content
    assert downloader.requested_urls == {"aarch64": arm}


# ── 有值即用：版本未变 / 版本降级也走服务端值，不再强制下载 ──────────────────────


async def test_same_version_server_hash_unchanged_leaves_pkgbuild(
    tmp_path: Path,
) -> None:
    """版本相同且服务端值等于 PKGBUILD 现值 → 不写盘、不下载安装包"""
    body = _QINGJIAN_PKGBUILD.replace("1111", "srv-b2-x")
    pkgbuild = _write_pkgbuild(tmp_path, body)
    updater, downloader = _updater(
        tmp_path,
        _metadata_body(
            "0.4.0",
            {"x86_64": _QINGJIAN_V0_5_URL},
            hashes={"x86_64": {"b2": "srv-b2-x"}},
            hashes_expected=True,
        ),
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is True
    assert pkgbuild.read_text(encoding="utf-8") == body
    assert downloader.requested_urls == {}


async def test_same_version_server_hash_changed_bumps_pkgrel(
    tmp_path: Path,
) -> None:
    """版本相同但服务端值不同于 PKGBUILD 现值 → 采用服务端值自增 pkgrel，不下载"""
    pkgbuild = _write_pkgbuild(tmp_path, _QINGJIAN_PKGBUILD)
    updater, downloader = _updater(
        tmp_path,
        _metadata_body(
            "0.4.0",
            {"x86_64": _QINGJIAN_V0_5_URL},
            hashes={"x86_64": {"b2": "srv-b2-x"}},
            hashes_expected=True,
        ),
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is True

    content = pkgbuild.read_text(encoding="utf-8")
    assert "pkgver=0.4.0" in content
    assert "pkgrel=4" in content
    assert "b2sums_x86_64=('srv-b2-x')" in content
    # 版本未变时不改 source，也不该下载安装包
    assert "qingjian-0.4.0-linux-x86_64.tar.gz" in content
    assert downloader.requested_urls == {}


async def test_downgrade_server_hash_verifies_without_download_or_write(
    tmp_path: Path,
) -> None:
    """版本降级命中服务端值 → 不下载、不改写 PKGBUILD，仅验证并返回成功"""
    pkgbuild = _write_pkgbuild(tmp_path, _QINGJIAN_PKGBUILD)
    updater, downloader = _updater(
        tmp_path,
        _metadata_body(
            "0.3.0",
            {"x86_64": _QINGJIAN_V0_5_URL},
            hashes={"x86_64": {"b2": "srv-b2-x"}},
            hashes_expected=True,
        ),
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is True
    assert pkgbuild.read_text(encoding="utf-8") == _QINGJIAN_PKGBUILD
    assert downloader.requested_urls == {}


async def test_downgrade_without_server_hash_downloads_to_verify(
    tmp_path: Path,
) -> None:
    """版本降级且服务端无值 → 为验证而下载，但依旧不改写 PKGBUILD"""
    pkgbuild = _write_pkgbuild(tmp_path, _QINGJIAN_PKGBUILD)
    updater, downloader = _updater(
        tmp_path,
        _metadata_body("0.3.0", {"x86_64": _QINGJIAN_V0_5_URL}),
    )

    assert await updater.update_package("qingjian", _qingjian_config()) is True
    assert pkgbuild.read_text(encoding="utf-8") == _QINGJIAN_PKGBUILD
    assert downloader.requested_urls == {"x86_64": _QINGJIAN_V0_5_URL}


# ── noextract + :: 别名 + SKIP 占位（mm3a-studio-bin 初始接入形态） ────────────


async def test_aliased_noextract_skip_replaced_on_same_version(tmp_path: Path) -> None:
    """首次发版（同为 1.0.0）：SKIP 被真实 b2 校验和替换，别名与 noextract 原样保留"""
    pkgbuild = _write_pkgbuild(tmp_path, _MM3A_PKGBUILD)
    x64 = (
        "https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0/"
        "MM3A-Studio-v1.0.0-x86_64.pkg.tar.zst"
    )
    arm = (
        "https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0/"
        "MM3A-Studio-v1.0.0-aarch64.pkg.tar.zst"
    )
    config = PackageConfig(
        name="mm3a-studio-bin",
        pkgbuild="PKGBUILD",
        arch=["x86_64", "aarch64"],
        update_source_url=True,
    )
    updater, downloader = _updater(
        tmp_path, _metadata_body("1.0.0", {"x86_64": x64, "aarch64": arm})
    )

    assert await updater.update_package("mm3a-studio-bin", config) is True

    content = pkgbuild.read_text(encoding="utf-8")
    checksum = downloader.expected_checksum()
    assert "pkgver=1.0.0" in content
    assert "pkgrel=2" in content
    assert f"b2sums_x86_64=('{checksum}')" in content
    assert f"b2sums_aarch64=('{checksum}')" in content
    assert '"MM3A-Studio-v${pkgver}-x86_64.pkg.tar.zst"' in content
    assert f'source_x86_64=("MM3A-Studio-v${{pkgver}}-x86_64.pkg.tar.zst::{x64}")' in content
    assert f'source_aarch64=("MM3A-Studio-v${{pkgver}}-aarch64.pkg.tar.zst::{arm}")' in content


async def test_aliased_noextract_version_bump_updates_literal_url(
    tmp_path: Path,
) -> None:
    """1.0.0 → 1.1.0：保留 ${pkgver} 别名与 noextract，字面 URL、pkgver 与校验和全部更新"""
    pkgbuild = _write_pkgbuild(tmp_path, _MM3A_PKGBUILD)
    x64 = (
        "https://github.com/awsl1414/mm3a-studio/releases/download/v1.1.0/"
        "MM3A-Studio-v1.1.0-x86_64.pkg.tar.zst"
    )
    arm = (
        "https://github.com/awsl1414/mm3a-studio/releases/download/v1.1.0/"
        "MM3A-Studio-v1.1.0-aarch64.pkg.tar.zst"
    )
    config = PackageConfig(
        name="mm3a-studio-bin",
        pkgbuild="PKGBUILD",
        arch=["x86_64", "aarch64"],
        update_source_url=True,
    )
    updater, downloader = _updater(
        tmp_path, _metadata_body("1.1.0", {"x86_64": x64, "aarch64": arm})
    )

    assert await updater.update_package("mm3a-studio-bin", config) is True

    content = pkgbuild.read_text(encoding="utf-8")
    checksum = downloader.expected_checksum()
    assert "pkgver=1.1.0" in content
    assert "pkgrel=1" in content
    assert '"MM3A-Studio-v${pkgver}-x86_64.pkg.tar.zst"' in content
    assert '"MM3A-Studio-v${pkgver}-aarch64.pkg.tar.zst"' in content
    assert f'source_x86_64=("MM3A-Studio-v${{pkgver}}-x86_64.pkg.tar.zst::{x64}")' in content
    assert f'source_aarch64=("MM3A-Studio-v${{pkgver}}-aarch64.pkg.tar.zst::{arm}")' in content
    assert f"b2sums_x86_64=('{checksum}')" in content
    assert f"b2sums_aarch64=('{checksum}')" in content


# ── mm3a-studio-pre-bin 预发布通道改写流程 ──────────────────────────────────


async def test_mm3a_pre_version_bump_normalizes_and_rewrites(tmp_path: Path) -> None:
    """1.0.0_beta.1 → 1.1.0_beta.1：pkgver 无连字符，双架构 URL 与 b2sums 完整改写"""
    pkgbuild = _write_pkgbuild(tmp_path, _MM3A_PRE_PKGBUILD)
    config = PackageConfig(
        name="mm3a-studio-pre-bin",
        pkgbuild="PKGBUILD",
        arch=["x86_64", "aarch64"],
        update_source_url=True,
    )
    x64 = (
        "https://github.com/awsl1414/mm3a-studio/releases/download/v1.1.0-beta.1/"
        "MM3A-Studio-v1.1.0-beta.1-x86_64.pkg.tar.zst"
    )
    arm = (
        "https://github.com/awsl1414/mm3a-studio/releases/download/v1.1.0-beta.1/"
        "MM3A-Studio-v1.1.0-beta.1-aarch64.pkg.tar.zst"
    )
    updater, downloader = _updater(
        tmp_path, _metadata_body("1.1.0_beta.1", {"x86_64": x64, "aarch64": arm})
    )

    assert await updater.update_package("mm3a-studio-pre-bin", config) is True

    content = pkgbuild.read_text(encoding="utf-8")
    checksum = downloader.expected_checksum()
    assert "pkgver=1.1.0_beta.1" in content
    assert "pkgver=" in content and "-" not in content.split("pkgver=", 1)[1].splitlines()[0]
    assert "pkgrel=1" in content
    assert '"${pkgname}-v${pkgver}-${pkgrel}-x86_64.pkg.tar.zst"' in content
    assert '"${pkgname}-v${pkgver}-${pkgrel}-aarch64.pkg.tar.zst"' in content
    assert (
        f'source_x86_64=("${{pkgname}}-v${{pkgver}}-${{pkgrel}}-x86_64.pkg.tar.zst::{x64}")'
        in content
    )
    assert (
        f'source_aarch64=("${{pkgname}}-v${{pkgver}}-${{pkgrel}}-aarch64.pkg.tar.zst::{arm}")'
        in content
    )
    assert f"b2sums_x86_64=('{checksum}')" in content
    assert f"b2sums_aarch64=('{checksum}')" in content


async def test_mm3a_pre_double_digit_beta_and_rc_progression(tmp_path: Path) -> None:
    """beta.2 → beta.10 → rc.1：验证数值序与预发布标识序均可触发改写且 pkgver 无 '-'"""
    pkgbuild = _write_pkgbuild(tmp_path, _MM3A_PRE_PKGBUILD)
    config = PackageConfig(
        name="mm3a-studio-pre-bin",
        pkgbuild="PKGBUILD",
        arch=["x86_64", "aarch64"],
        update_source_url=True,
    )
    for pkgver, tag in [
        ("1.1.0_beta.2", "v1.1.0-beta.2"),
        ("1.1.0_beta.10", "v1.1.0-beta.10"),
        ("1.1.0_rc.1", "v1.1.0-rc.1"),
    ]:
        x64 = (
            f"https://github.com/awsl1414/mm3a-studio/releases/download/{tag}/"
            f"MM3A-Studio-{tag}-x86_64.pkg.tar.zst"
        )
        arm = (
            f"https://github.com/awsl1414/mm3a-studio/releases/download/{tag}/"
            f"MM3A-Studio-{tag}-aarch64.pkg.tar.zst"
        )
        updater, downloader = _updater(
            tmp_path, _metadata_body(pkgver, {"x86_64": x64, "aarch64": arm})
        )
        assert await updater.update_package("mm3a-studio-pre-bin", config) is True
        content = pkgbuild.read_text(encoding="utf-8")
        checksum = downloader.expected_checksum()
        assert f"pkgver={pkgver}" in content
        assert "-" not in pkgver
        assert f"::{x64}" in content
        assert f"::{arm}" in content
        assert f"b2sums_x86_64=('{checksum}')" in content
        assert f"b2sums_aarch64=('{checksum}')" in content
