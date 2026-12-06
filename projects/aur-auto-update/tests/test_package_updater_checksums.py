"""PackageUpdater._get_checksums 取数的单测。

覆盖 URL 优先级（download_urls 优先、缺失退回 urls）、完整性校验，以及「有值即用、
缺失才下载」与回退告警的区分。不触真实网络/aria2c：用桩下载器替换实例属性，
文件内容由桩写入本地临时文件，校验和走真实计算路径。
"""

import logging
from pathlib import Path
from typing import cast

import pytest

from aur_auto_update.constants import ArchEnum
from aur_auto_update.parsers.api_parser import ParsedPackage
from aur_auto_update.services.package_updater import PackageUpdater
from aur_auto_update.utils.downloader import Downloader, DownloadResult


class _FakeDownloader:
    """记录各架构请求 URL 的桩下载器：默认写固定内容，``fail=True`` 模拟失败。"""

    def __init__(self, fail: bool = False) -> None:
        self.requested_urls: dict[str, str] = {}
        self._fail = fail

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
            dest.write_bytes(b"payload")
            results[arch] = DownloadResult(success=True, file_path=dest)
        return results

    def as_downloader(self) -> Downloader:
        """伪装成 Downloader 供 PackageUpdater 使用（ty 兼容）。"""
        return cast(Downloader, self)


def _updater(tmp_path: Path, fake: _FakeDownloader) -> PackageUpdater:
    """绕开 __init__（其依赖 config.yaml 与 aria2c），只装配 _get_checksums 所需属性。"""
    updater = object.__new__(PackageUpdater)
    updater.pkgbuild_root = tmp_path
    updater.downloader = fake.as_downloader()
    return updater


def _parsed(
    urls: dict[str, str],
    download_urls: dict[str, str] | None = None,
    hashes: dict[str, dict[str, str]] | None = None,
    hashes_expected: bool = False,
) -> ParsedPackage:
    return ParsedPackage(
        version="1.0.0",
        urls=urls,
        download_urls=download_urls or {},
        hashes=hashes or {},
        hashes_expected=hashes_expected,
    )


async def test_get_checksums_prefers_download_urls(tmp_path: Path) -> None:
    """下载时优先使用实时可下载链接（QQ 签名场景）"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(
            urls={"x86_64": "https://raw/x.deb"},
            download_urls={"x86_64": "https://signed/x.deb"},
        ),
        [ArchEnum.X86_64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is True
    assert set(checksums) == {"x86_64"}
    assert fake.requested_urls == {"x86_64": "https://signed/x.deb"}


async def test_get_checksums_falls_back_to_urls(tmp_path: Path) -> None:
    """download_urls 中该架构缺失（如签名失败被过滤）→ 回退原始 urls 下载"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(urls={"x86_64": "https://raw/x.deb"}),
        [ArchEnum.X86_64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is True
    assert set(checksums) == {"x86_64"}
    assert fake.requested_urls == {"x86_64": "https://raw/x.deb"}


async def test_get_checksums_no_url_skips_arch(tmp_path: Path) -> None:
    """urls 与 download_urls 均无该架构 → 不下载，返回空校验和与失败标记"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(urls={}),
        [ArchEnum.X86_64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is False
    assert checksums == {}
    assert fake.requested_urls == {}


async def test_get_checksums_partial_arch_without_url_fails(tmp_path: Path) -> None:
    """多架构缺一且该架构无任何可用 URL → 立即整体失败，不下载其余架构"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(urls={"x86_64": "https://raw/x.deb"}),
        [ArchEnum.X86_64, ArchEnum.AARCH64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is False
    assert checksums == {}
    # 缺 URL 已注定整体放弃，不应白下载 x86_64 的安装包
    assert fake.requested_urls == {}


async def test_get_checksums_verify_only_all_server_covers_without_download(
    tmp_path: Path,
) -> None:
    """仅验证模式且服务端覆盖全部架构：不下载即通过"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(
            urls={"x86_64": "https://raw/x.deb"},
            hashes={"x86_64": {"b2": "b2x"}},
        ),
        [ArchEnum.X86_64],
        "qq",
        "1.0.0",
        "b2",
        verify_only=True,
    )
    assert success is True
    assert checksums == {"x86_64": "b2x"}
    assert fake.requested_urls == {}


async def test_get_checksums_verify_only_download_failure_keeps_success(
    tmp_path: Path,
) -> None:
    """仅验证模式下载失败仍返回 success=True，checksums 为空由调用方判定"""
    fake = _FakeDownloader(fail=True)
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(urls={"x86_64": "https://raw/x.deb"}),
        [ArchEnum.X86_64],
        "qq",
        "1.0.0",
        "b2",
        verify_only=True,
    )
    assert success is True
    assert checksums == {}


# ── 服务端校验和：命中即不下载，缺失才回退 ─────────────────────────────────


async def test_get_checksums_uses_server_value_without_download(
    tmp_path: Path,
) -> None:
    """服务端提供生效算法 → 直接采用，完全不下载安装包

    这是把计算放在国内 metadata 的目的：境外 CI 省掉整包下载。
    """
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(
            urls={"x86_64": "https://raw/x.deb"},
            download_urls={"x86_64": "https://signed/x.deb"},
            hashes={"x86_64": {"b2": "server-b2", "sha512": "server-512"}},
        ),
        [ArchEnum.X86_64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is True
    assert checksums == {"x86_64": "server-b2"}
    assert fake.requested_urls == {}


async def test_get_checksums_mixed_arch_downloads_only_missing(
    tmp_path: Path,
) -> None:
    """部分架构有服务端值：只为缺失架构下载，已覆盖架构不重复下载"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(
            urls={
                "x86_64": "https://raw/x.deb",
                "aarch64": "https://raw/a.deb",
            },
            hashes={"x86_64": {"b2": "server-b2"}},
        ),
        [ArchEnum.X86_64, ArchEnum.AARCH64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is True
    assert checksums["x86_64"] == "server-b2"
    assert "aarch64" in checksums
    assert fake.requested_urls == {"aarch64": "https://raw/a.deb"}


async def test_get_checksums_server_other_algorithm_falls_back(
    tmp_path: Path,
) -> None:
    """服务端只有别的算法 → 生效算法视为缺失，回退下载本地计算"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(
            urls={"x86_64": "https://raw/x.deb"},
            hashes={"x86_64": {"sha256": "server-sha256"}},
        ),
        [ArchEnum.X86_64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is True
    assert fake.requested_urls == {"x86_64": "https://raw/x.deb"}
    assert checksums["x86_64"] != "server-sha256"


@pytest.mark.parametrize(
    "urls",
    [
        {"x86_64": "https://raw/x.deb", "aarch64": "https://raw/a.deb"},
        {},
    ],
)
async def test_get_checksums_all_arch_server_values_skips_download(
    tmp_path: Path, urls: dict[str, str]
) -> None:
    """全部架构都有服务端值：无架构需要下载，无论有无 URL 都必须成功"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    checksums, success = await updater._get_checksums(
        _parsed(
            urls=urls,
            hashes={
                "x86_64": {"b2": "b2x"},
                "aarch64": {"b2": "b2a"},
            },
        ),
        [ArchEnum.X86_64, ArchEnum.AARCH64],
        "qq",
        "1.0.0",
        "b2",
    )
    assert success is True
    assert checksums == {"x86_64": "b2x", "aarch64": "b2a"}
    assert fake.requested_urls == {}


# ── 回退告警：区分「服务端应给未给」与「按设计本地计算」 ──────────────────


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


async def test_get_checksums_missing_value_warns_when_expected(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """hashes_expected=true 却缺值 → 回退下载，并告警指明缺失的架构"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    with caplog.at_level(logging.WARNING):
        checksums, success = await updater._get_checksums(
            _parsed(
                urls={
                    "x86_64": "https://raw/x.deb",
                    "aarch64": "https://raw/a.deb",
                },
                hashes={"x86_64": {"b2": "server-b2"}},
                hashes_expected=True,
            ),
            [ArchEnum.X86_64, ArchEnum.AARCH64],
            "qq",
            "1.0.0",
            "b2",
        )

    assert success is True
    assert checksums["x86_64"] == "server-b2"
    assert fake.requested_urls == {"aarch64": "https://raw/a.deb"}
    warnings = _warnings(caplog)
    assert any("服务端校验和缺失" in msg and "aarch64" in msg for msg in warnings)
    # 告警只列缺失架构，已覆盖的 x86_64 不在其中
    assert not any("服务端校验和缺失" in msg and "x86_64" in msg for msg in warnings)


async def test_get_checksums_missing_value_warns_when_expected_and_no_url(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """承诺了校验和却连下载 URL 都没有：仍先告警缺失，再按既有语义失败"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    with caplog.at_level(logging.WARNING):
        checksums, success = await updater._get_checksums(
            _parsed(urls={}, hashes_expected=True),
            [ArchEnum.X86_64],
            "qq",
            "1.0.0",
            "b2",
        )
    assert success is False
    assert checksums == {}
    assert any("服务端校验和缺失" in msg for msg in _warnings(caplog))


async def test_get_checksums_missing_value_does_not_warn_when_not_expected(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """hashes_expected=false（含字段缺失，解析器归为 false）→ 回退属设计内路径，不告警"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    with caplog.at_level(logging.WARNING):
        checksums, success = await updater._get_checksums(
            _parsed(urls={"x86_64": "https://raw/x.deb"}),
            [ArchEnum.X86_64],
            "qq",
            "1.0.0",
            "b2",
        )

    assert success is True
    assert fake.requested_urls == {"x86_64": "https://raw/x.deb"}
    assert set(checksums) == {"x86_64"}
    assert _warnings(caplog) == []


async def test_get_checksums_expected_and_covered_does_not_warn(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """hashes_expected=true 且服务端全覆盖 → 不下载也不告警"""
    fake = _FakeDownloader()
    updater = _updater(tmp_path, fake)
    with caplog.at_level(logging.WARNING):
        checksums, success = await updater._get_checksums(
            _parsed(
                urls={"x86_64": "https://raw/x.deb"},
                hashes={"x86_64": {"b2": "server-b2"}},
                hashes_expected=True,
            ),
            [ArchEnum.X86_64],
            "qq",
            "1.0.0",
            "b2",
        )
    assert success is True
    assert checksums == {"x86_64": "server-b2"}
    assert fake.requested_urls == {}
    assert _warnings(caplog) == []
