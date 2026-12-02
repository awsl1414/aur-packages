"""VCS 包更新路径端到端单测：只改 pkgver/pkgrel，不碰 source/sums。

``PackageUpdater`` 构造依赖 config.yaml 与 aria2c，这里绕开 ``__init__``，用桩替换
``vcs_version_service``；PKGBUILD 用临时文件，版本查询不触网络。
"""

from pathlib import Path
from typing import cast

from aur_auto_update.config import PackageConfig, VcsSourceConfig
from aur_auto_update.services.package_updater import PackageUpdater
from aur_auto_update.services.vcs_version_service import (
    VcsVersionError,
    VcsVersionService,
)

VCS_PKGBUILD: str = """\
pkgname=demo-git
pkgver=r120.c1cb167
pkgrel=3
arch=('x86_64')
source=("${pkgname}::git+https://example.com/demo.git")
b2sums=('SKIP')
"""


class _FakeVcsService:
    """返回固定短 SHA 的桩，记录调用参数"""

    def __init__(self, sha: str) -> None:
        self._sha = sha
        self.calls: list[tuple[str, str, int]] = []

    async def probe(self, repo: str, ref: str, short_sha_length: int = 7) -> str:
        self.calls.append((repo, ref, short_sha_length))
        return self._sha

    def as_service(self) -> VcsVersionService:
        return cast(VcsVersionService, self)


def _setup(
    tmp_path: Path, body: str, sha: str
) -> tuple[PackageUpdater, PackageConfig, Path, _FakeVcsService]:
    pkgbuild = tmp_path / "PKGBUILD"
    pkgbuild.write_text(body, encoding="utf-8")
    updater = object.__new__(PackageUpdater)
    updater.pkgbuild_root = tmp_path
    fake = _FakeVcsService(sha)
    updater.vcs_version_service = fake.as_service()
    config = PackageConfig(
        name="demo-git",
        pkgbuild="PKGBUILD",
        arch=["x86_64"],
        vcs=VcsSourceConfig(repo="https://example.com/demo.git"),
    )
    return updater, config, pkgbuild, fake


async def test_same_sha_leaves_file_untouched(tmp_path: Path) -> None:
    """远端短 SHA 与 pkgver 一致 → 返回成功且文件逐字节不变"""
    updater, config, pkgbuild, fake = _setup(tmp_path, VCS_PKGBUILD, "c1cb167")
    assert await updater.update_package("demo-git", config) is True
    assert pkgbuild.read_text(encoding="utf-8") == VCS_PKGBUILD
    assert fake.calls == [("https://example.com/demo.git", "HEAD", 7)]


async def test_new_sha_updates_pkgver_and_resets_pkgrel(tmp_path: Path) -> None:
    """远端 SHA 变化 → pkgver 换短 SHA、保留前缀，pkgrel 重置为 1"""
    updater, config, pkgbuild, _fake = _setup(tmp_path, VCS_PKGBUILD, "abcdef1")
    assert await updater.update_package("demo-git", config) is True
    content = pkgbuild.read_text(encoding="utf-8")
    assert "pkgver=r120.abcdef1" in content
    assert "pkgrel=1" in content
    assert "pkgver=r120.c1cb167" not in content


async def test_source_and_sums_preserved(tmp_path: Path) -> None:
    """更新后 source 与 b2sums 保持原样（VCS 源校验和约定为 SKIP）"""
    updater, config, pkgbuild, _fake = _setup(tmp_path, VCS_PKGBUILD, "abcdef1")
    assert await updater.update_package("demo-git", config) is True
    content = pkgbuild.read_text(encoding="utf-8")
    assert 'source=("${pkgname}::git+https://example.com/demo.git")' in content
    assert "b2sums=('SKIP')" in content


async def test_probe_failure_returns_false(tmp_path: Path) -> None:
    """版本查询抛 VcsVersionError → 该包记为失败，文件不被修改"""

    class _FailingVcs:
        async def probe(self, repo: str, ref: str, short_sha_length: int = 7) -> str:
            raise VcsVersionError(f"git ls-remote 失败（{repo} {ref}）")

    updater, config, pkgbuild, _fake = _setup(tmp_path, VCS_PKGBUILD, "abcdef1")
    updater.vcs_version_service = cast(VcsVersionService, _FailingVcs())
    assert await updater.update_package("demo-git", config) is False
    assert pkgbuild.read_text(encoding="utf-8") == VCS_PKGBUILD


async def test_missing_pkgbuild_returns_false(tmp_path: Path) -> None:
    """PKGBUILD 不存在 → 返回失败，不调用远端查询"""
    updater = object.__new__(PackageUpdater)
    updater.pkgbuild_root = tmp_path
    fake = _FakeVcsService("abcdef1")
    updater.vcs_version_service = fake.as_service()
    config = PackageConfig(
        name="demo-git",
        pkgbuild="PKGBUILD",
        arch=["x86_64"],
        vcs=VcsSourceConfig(repo="https://example.com/demo.git"),
    )
    assert await updater.update_package("demo-git", config) is False
    assert fake.calls == []
