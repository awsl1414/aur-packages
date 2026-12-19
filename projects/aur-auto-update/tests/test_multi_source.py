"""多远程源（multi-source）PKGBUILD 编辑与更新端到端离线测试。"""

import json
from pathlib import Path
from typing import Any, cast

import pytest

from aur_auto_update.config import (
    ApiSettings,
    ConfigLoader,
    PackageConfig,
    Settings,
)
from aur_auto_update.parsers.api_parser import ApiParser
from aur_auto_update.pkgbuild_editor import PKGBUILDEditor
from aur_auto_update.services.package_updater import PackageUpdater
from aur_auto_update.services.package_version_provider import PackageVersionProvider
from aur_auto_update.utils.downloader import DownloadResult
from aur_auto_update.utils.hash import calculate_file_hash

_DUAL_DEB_PKGBUILD = """\
_ghurl="https://github.com/qingjian-team/qingjian"
pkgname=qingjian-fcitx5-bin
pkgver=0.4.1
pkgrel=1
arch=('x86_64')
source_x86_64=(
    "${_ghurl}/releases/download/v${pkgver}/qingjian-${pkgver}-linux-x86_64.deb"
    "${_ghurl}/releases/download/v${pkgver}/qingjian-fcitx5-${pkgver}-linux-x86_64.deb"
)
b2sums_x86_64=(
    'old_main_sum'
    'old_fcitx5_sum'
)
"""


class _FakeFetcher:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    async def fetch_text(self, url: str) -> str:
        return json.dumps(self._payload)


class _FakeDownloader:
    def __init__(
        self,
        contents: dict[str, bytes],
        *,
        fail_urls: set[str] | None = None,
    ) -> None:
        self._contents = contents
        self._fail_urls = fail_urls or set()
        self.requested_urls: list[str] = []

    async def download_all(
        self, downloads: dict[str, tuple[str, Path]]
    ) -> dict[str, DownloadResult]:
        results: dict[str, DownloadResult] = {}
        for key, (url, dest) in downloads.items():
            self.requested_urls.append(url)
            if url in self._fail_urls:
                results[key] = DownloadResult(success=False, error="network error")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(self._contents[url])
            results[key] = DownloadResult(success=True, file_path=dest)
        return results


def _make_updater(
    tmp_path: Path,
    payload: dict[str, object],
    downloader: _FakeDownloader,
) -> PackageUpdater:
    updater = PackageUpdater.__new__(PackageUpdater)
    updater.config = ConfigLoader(
        settings=Settings(api=ApiSettings(base_url="https://metadata.test/api/v1/packages")),
        packages={},
        base_dir=tmp_path,
    )
    updater.pkgbuild_root = tmp_path
    updater.parser = ApiParser()
    updater.fetcher = cast(Any, _FakeFetcher(payload))
    updater.version_provider = PackageVersionProvider(
        updater.fetcher, updater.parser, github=cast(Any, None)
    )
    updater.downloader = cast(Any, downloader)
    return updater


def _qingjian_cfg() -> PackageConfig:
    return PackageConfig(
        name="qingjian",
        pkgbuild="packages/qingjian-fcitx5-bin/PKGBUILD",
        arch=["x86_64"],
        update_source_url=False,
    )


def test_editor_expands_multi_source_and_updates_multiline_sums(tmp_path: Path) -> None:
    path = tmp_path / "PKGBUILD"
    path.write_text(_DUAL_DEB_PKGBUILD, encoding="utf-8")
    editor = PKGBUILDEditor(path)

    remotes = editor.get_remote_source_urls(arch="x86_64", pkgver="0.4.2", pkgrel=1)
    assert remotes == [
        (
            0,
            "https://github.com/qingjian-team/qingjian/releases/download/v0.4.2/qingjian-0.4.2-linux-x86_64.deb",
        ),
        (
            1,
            "https://github.com/qingjian-team/qingjian/releases/download/v0.4.2/qingjian-fcitx5-0.4.2-linux-x86_64.deb",
        ),
    ]
    assert editor.get_checksums(arch="x86_64") == ["old_main_sum", "old_fcitx5_sum"]

    editor.update_checksums(["new_main", "new_fcitx5"], "b2", arch="x86_64")
    assert editor.get_checksums(arch="x86_64") == ["new_main", "new_fcitx5"]
    editor.save()
    saved = path.read_text(encoding="utf-8")
    assert "b2sums_x86_64=(\n    'new_main'\n    'new_fcitx5'\n)" in saved


def test_editor_rejects_unresolved_source_var(tmp_path: Path) -> None:
    path = tmp_path / "PKGBUILD"
    path.write_text(
        'source_x86_64=("${_unknown}/app-${pkgver}.deb")\n',
        encoding="utf-8",
    )
    editor = PKGBUILDEditor(path)

    with pytest.raises(ValueError, match="未解析的变量引用"):
        editor.get_remote_source_urls(arch="x86_64", pkgver="1.0.0")


def test_editor_rejects_newline_in_checksums(tmp_path: Path) -> None:
    path = tmp_path / "PKGBUILD"
    path.write_text(_DUAL_DEB_PKGBUILD, encoding="utf-8")
    editor = PKGBUILDEditor(path)

    with pytest.raises(ValueError, match="换行符"):
        editor.update_checksums(["abc\ndef", "xyz"], "b2", arch="x86_64")


async def test_updater_bumps_version_and_both_checksums(tmp_path: Path) -> None:
    pkg_path = tmp_path / "packages/qingjian-fcitx5-bin/PKGBUILD"
    pkg_path.parent.mkdir(parents=True)
    pkg_path.write_text(_DUAL_DEB_PKGBUILD, encoding="utf-8")

    url_main = "https://github.com/qingjian-team/qingjian/releases/download/v0.4.2/qingjian-0.4.2-linux-x86_64.deb"
    url_fcitx5 = "https://github.com/qingjian-team/qingjian/releases/download/v0.4.2/qingjian-fcitx5-0.4.2-linux-x86_64.deb"
    main_bytes = b"main-deb-0.4.2"
    fcitx5_bytes = b"fcitx5-deb-0.4.2"
    downloader = _FakeDownloader({url_main: main_bytes, url_fcitx5: fcitx5_bytes})
    updater = _make_updater(
        tmp_path,
        {
            "code": 0,
            "data": {
                "name": "qingjian",
                "version": "0.4.2",
                "urls": {"x86_64": url_main},
                "download_urls": {"x86_64": url_main},
            },
        },
        downloader,
    )

    assert await updater.update_package("qingjian-fcitx5-bin", _qingjian_cfg()) is True

    assert set(downloader.requested_urls) == {url_main, url_fcitx5}
    editor = PKGBUILDEditor(pkg_path)
    assert editor.get_pkgver() == "0.4.2"
    assert editor.get_pkgrel() == 1
    assert "${_ghurl}/releases/download/v${pkgver}/qingjian-${pkgver}-linux-x86_64.deb" in editor.content

    f1 = tmp_path / "m"
    f2 = tmp_path / "f"
    f1.write_bytes(main_bytes)
    f2.write_bytes(fcitx5_bytes)
    assert editor.get_checksums(arch="x86_64") == [
        calculate_file_hash(f1, "b2"),
        calculate_file_hash(f2, "b2"),
    ]


async def test_updater_bumps_pkgrel_when_only_second_deb_changes(tmp_path: Path) -> None:
    pkg_path = tmp_path / "packages/qingjian-fcitx5-bin/PKGBUILD"
    pkg_path.parent.mkdir(parents=True)

    url_main = "https://github.com/qingjian-team/qingjian/releases/download/v0.4.1/qingjian-0.4.1-linux-x86_64.deb"
    url_fcitx5 = "https://github.com/qingjian-team/qingjian/releases/download/v0.4.1/qingjian-fcitx5-0.4.1-linux-x86_64.deb"
    f1 = tmp_path / "m"
    f2 = tmp_path / "f"
    f1.write_bytes(b"main-same")
    f2.write_bytes(b"fcitx5-old")
    old_main_hash = calculate_file_hash(f1, "b2")
    old_fcitx5_hash = calculate_file_hash(f2, "b2")

    pkg_path.write_text(
        _DUAL_DEB_PKGBUILD.replace("old_main_sum", old_main_hash).replace(
            "old_fcitx5_sum", old_fcitx5_hash
        ),
        encoding="utf-8",
    )

    f2_new = tmp_path / "f_new"
    f2_new.write_bytes(b"fcitx5-rebuilt")
    new_fcitx5_hash = calculate_file_hash(f2_new, "b2")

    downloader = _FakeDownloader(
        {url_main: b"main-same", url_fcitx5: b"fcitx5-rebuilt"}
    )
    updater = _make_updater(
        tmp_path,
        {
            "code": 0,
            "data": {
                "name": "qingjian",
                "version": "0.4.1",
                "urls": {"x86_64": url_main},
                "download_urls": {"x86_64": url_main},
            },
        },
        downloader,
    )

    assert await updater.update_package("qingjian-fcitx5-bin", _qingjian_cfg()) is True

    editor = PKGBUILDEditor(pkg_path)
    assert editor.get_pkgver() == "0.4.1"
    assert editor.get_pkgrel() == 2
    assert editor.get_checksums(arch="x86_64") == [old_main_hash, new_fcitx5_hash]


async def test_updater_aborts_when_second_deb_download_fails(tmp_path: Path) -> None:
    pkg_path = tmp_path / "packages/qingjian-fcitx5-bin/PKGBUILD"
    pkg_path.parent.mkdir(parents=True)
    pkg_path.write_text(_DUAL_DEB_PKGBUILD, encoding="utf-8")

    url_main = "https://github.com/qingjian-team/qingjian/releases/download/v0.4.2/qingjian-0.4.2-linux-x86_64.deb"
    url_fcitx5 = "https://github.com/qingjian-team/qingjian/releases/download/v0.4.2/qingjian-fcitx5-0.4.2-linux-x86_64.deb"
    downloader = _FakeDownloader(
        {url_main: b"main-deb-0.4.2"}, fail_urls={url_fcitx5}
    )
    updater = _make_updater(
        tmp_path,
        {
            "code": 0,
            "data": {
                "name": "qingjian",
                "version": "0.4.2",
                "urls": {"x86_64": url_main},
                "download_urls": {"x86_64": url_main},
            },
        },
        downloader,
    )

    assert await updater.update_package("qingjian-fcitx5-bin", _qingjian_cfg()) is False
    assert pkg_path.read_text(encoding="utf-8") == _DUAL_DEB_PKGBUILD
