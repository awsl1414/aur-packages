"""采集全链路离线测试：真实 packages.toml → registry → PackageService → 落库。

与 ``test_rule_parser``（只测规则函数）和 ``test_package_service``（用恒等
FakeParser 只测编排）不同，这里把两者接起来：包定义取自仓库真实
``configs/packages.toml``，解析器由 ``get_parser`` 按 parser_type + parser_config
构造，版本源响应用 ``fixtures/`` 下抓取的真实上游快照，fetcher 用 FakeFetcher。
新增包时补一份真实上游响应 fixture 即可离线验证整条采集链路，不触网。

夹具来源（抓取时间 2026-12-03）：
- GitHub Releases / PyPI JSON / Navicat 页面 / Trae manifest：真实完整响应
- zcode：真实官网 HTML；deb 头部取自真实 ``ZCode-3.14.0-linux-x64.deb``

``test_every_package_has_offline_coverage`` 会在新增包未补夹具时失败，提示补齐
而不是静默放过。
"""

import json
from pathlib import Path
from typing import Any

import pytest

from aur_metadata.config import PackageConfig, load_packages
from aur_metadata.models import Package, PackageVersion
from aur_metadata.services.package_seeder import sync_packages_from_config
from aur_metadata.services.package_service import CollectFailedError, PackageService
from aur_metadata.services.registry_loader import load_registry_from_db
from tests.fakes import DEFAULT_PACKAGE_NAMES, FakeFetcher, make_app_config

_APP_CONFIG = make_app_config()

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_FIXTURES = Path(__file__).parent / "fixtures"


def _fixture(name: str) -> str:
    return (_FIXTURES / name).read_text(encoding="utf-8")


# 上游响应与期望：file 为 fixture 文件名；head 为安装包头部字节（版本从安装包
# 提取的包用）；expected 是在当前 packages.toml 规则下的版本与各架构 URL。
_SOURCES: dict[str, dict[str, Any]] = {
    "navicat": {
        "file": "navicat_release_note.html",
        "expected": {
            "version": "17.3.10",
            "urls": {
                "x86_64": "https://dn.navicat.com/download/navicat17-premium-cs-x86_64.AppImage",
                "aarch64": "https://dn.navicat.com/download/navicat17-premium-cs-aarch64.AppImage",
            },
        },
    },
    "bt-dualboot-ng": {
        "file": "pypi_bt_dualboot_ng.json",
        "expected": {
            "version": "2.1.2",
            "urls": {
                "any": "https://files.pythonhosted.org/packages/83/2a/"
                "f05096b724a9207068b8db0a740f94b7cca6b4745bbf5ead81102deeb4ab/"
                "bt_dualboot_ng-2.1.2.tar.gz",
            },
        },
    },
    "trae": {
        "file": "trae_latest_intl.json",
        "expected": {
            "version": "2.3.106769",
            "urls": {
                "x86_64": "https://lf-cdn.trae.com.cn/obj/trae-com-cn/pkg/app/releases/"
                "stable/2.3.106769/linux/TRAE-linux-x64.tar.gz",
                "aarch64": "https://lf-cdn.trae.com.cn/obj/trae-com-cn/pkg/app/releases/"
                "stable/2.3.106769/linux/TRAE-linux-arm64.tar.gz",
            },
        },
    },
    "trae-sg": {
        "file": "trae_latest_intl.json",
        "expected": {
            "version": "2.3.106769",
            "urls": {
                "x86_64": "https://lf-cdn.trae.ai/obj/trae-ai-sg/pkg/app/releases/"
                "stable/2.3.106769/linux/TRAE-linux-x64.tar.gz",
                "aarch64": "https://lf-cdn.trae.ai/obj/trae-ai-sg/pkg/app/releases/"
                "stable/2.3.106769/linux/TRAE-linux-arm64.tar.gz",
            },
        },
    },
    "trae-us": {
        "file": "trae_latest_intl.json",
        "expected": {
            "version": "2.3.106769",
            "urls": {
                "x86_64": "https://lf-cdn.trae.ai/obj/trae-ai-us/pkg/app/releases/"
                "stable/2.3.106769/linux/TRAE-linux-x64.tar.gz",
                "aarch64": "https://lf-cdn.trae.ai/obj/trae-ai-us/pkg/app/releases/"
                "stable/2.3.106769/linux/TRAE-linux-arm64.tar.gz",
            },
        },
    },
    "trae-cn": {
        "file": "trae_latest_cn.json",
        "expected": {
            "version": "2.3.110868",
            "urls": {
                "x86_64": "https://lf-cdn.trae.com.cn/obj/trae-com-cn/pkg/app/releases/"
                "stable/2.3.110868/linux/TRAE_CN-linux-x64.tar.gz",
                "aarch64": "https://lf-cdn.trae.com.cn/obj/trae-com-cn/pkg/app/releases/"
                "stable/2.3.110868/linux/TRAE_CN-linux-arm64.tar.gz",
            },
        },
    },
    "zen-browser": {
        "file": "zen_release_twilight.json",
        "expected": {
            "version": "1.25t.20261111",
            "urls": {
                "x86_64": "https://github.com/zen-browser/desktop/releases/download/"
                "twilight-1/zen.linux-x86_64.tar.xz",
                "aarch64": "https://github.com/zen-browser/desktop/releases/download/"
                "twilight-1/zen.linux-aarch64.tar.xz",
            },
        },
    },
    "zcode": {
        "file": "zcode_cn_download.html",
        "head": (_FIXTURES / "zcode_deb_head.bin").read_bytes(),
        "expected": {
            "version": "3.14.0_7681",
            "urls": {
                "x86_64": "https://cdn-zcode.z.ai/zcode/electron/releases/3.14.0/"
                "linux-x64/ZCode-3.14.0-linux-x64.deb",
                "aarch64": "https://cdn-zcode.z.ai/zcode/electron/releases/3.14.0/"
                "linux-arm64/ZCode-3.14.0-linux-arm64.deb",
            },
        },
    },
    "rustmusic": {
        "file": "rustmusic_release_latest.json",
        "expected": {
            "version": "0.7.4",
            "urls": {
                "x86_64": "https://github.com/LingyunStudio/RustMusic/releases/download/"
                "v0.7.4/RustMusic_0.7.4_amd64.deb",
                "aarch64": "https://github.com/LingyunStudio/RustMusic/releases/download/"
                "v0.7.4/RustMusic_0.7.4_arm64.deb",
            },
        },
    },
    "qingjian": {
        "file": "qingjian_release_latest.json",
        "expected": {
            "version": "0.4.1",
            "urls": {
                "x86_64": "https://github.com/qingjian-team/qingjian/releases/download/"
                "v0.4.1/qingjian-0.4.1-linux-x86_64.deb",
            },
        },
    },
    "solomd": {
        "file": "solomd_release_latest.json",
        "expected": {
            "version": "5.4.9",
            "urls": {
                "x86_64": "https://github.com/zhitongblog/solomd/releases/download/"
                "v5.4.9/SoloMD_5.4.9_amd64.deb",
                "aarch64": "https://github.com/zhitongblog/solomd/releases/download/"
                "v5.4.9/SoloMD_5.4.9_arm64.deb",
            },
        },
    },
    "wechat-devtools-linux": {
        "file": "wechat_debugtools_release_latest.json",
        "expected": {
            "version": "2.02.2609250_2",
            "urls": {
                "x86_64": "https://github.com/msojocs/wechat-web-devtools-linux/releases/"
                "download/v2.02.2609250-2/"
                "WeChat_Dev_Tools_v2.02.2609250-2_x86_64_linux.tar.gz",
            },
        },
    },
    "antigravity-server-beta": {
        "file": "antigravity_preview.json",
        "expected": {
            # 版本只在 release name 里（tag 恒为 preview），且 pkgver 不允许连字符
            "version": "5.0.6_beta.2",
            "urls": {
                "x86_64": "https://github.com/lbjlaq/Antigravity-Manager/releases/"
                "download/preview/antigravity-server-linux-x86_64.tar.gz",
                "aarch64": "https://github.com/lbjlaq/Antigravity-Manager/releases/"
                "download/preview/antigravity-server-linux-aarch64.tar.gz",
            },
        },
    },
    # EasyTier：pre 取 releases 列表里最新的非 nightly prerelease；nightly 版本取自
    # release 正文（Commit + Changes since + 首条变更日期），资产名仍带 v2.7.1
    "easytier-pre-bin": {
        "file": "easytier_releases.json",
        "expected": {
            "version": "2.7.1",
            "urls": {
                "x86_64": "https://github.com/EasyTier/EasyTier/releases/download/v2.7.1/easytier-linux-x86_64-v2.7.1.zip",
                "aarch64": "https://github.com/EasyTier/EasyTier/releases/download/v2.7.1/easytier-linux-aarch64-v2.7.1.zip",
                "riscv64": "https://github.com/EasyTier/EasyTier/releases/download/v2.7.1/easytier-linux-riscv64-v2.7.1.zip",
                "loong64": "https://github.com/EasyTier/EasyTier/releases/download/v2.7.1/easytier-linux-loongarch64-v2.7.1.zip",
            },
        },
    },
    "easytier-gui-pre-bin": {
        "file": "easytier_releases.json",
        "expected": {
            "version": "2.7.1",
            "urls": {
                "x86_64": "https://github.com/EasyTier/EasyTier/releases/download/v2.7.1/easytier-gui_2.7.1_amd64.deb",
                "aarch64": "https://github.com/EasyTier/EasyTier/releases/download/v2.7.1/easytier-gui_2.7.1_arm64.deb",
            },
        },
    },
    "easytier-nightly-bin": {
        "file": "easytier_nightly_release.json",
        "expected": {
            "version": "2.7.1.r20261205.d6a1b6d",
            "urls": {
                "x86_64": "https://github.com/EasyTier/EasyTier/releases/download/nightly/easytier-linux-x86_64-v2.7.1.zip",
                "aarch64": "https://github.com/EasyTier/EasyTier/releases/download/nightly/easytier-linux-aarch64-v2.7.1.zip",
                "riscv64": "https://github.com/EasyTier/EasyTier/releases/download/nightly/easytier-linux-riscv64-v2.7.1.zip",
                "loong64": "https://github.com/EasyTier/EasyTier/releases/download/nightly/easytier-linux-loongarch64-v2.7.1.zip",
            },
        },
    },
    "easytier-gui-nightly-bin": {
        "file": "easytier_nightly_release.json",
        "expected": {
            "version": "2.7.1.r20261205.d6a1b6d",
            "urls": {
                "x86_64": "https://github.com/EasyTier/EasyTier/releases/download/nightly/easytier-gui_2.7.1_amd64.deb",
                "aarch64": "https://github.com/EasyTier/EasyTier/releases/download/nightly/easytier-gui_2.7.1_arm64.deb",
            },
        },
    },
    "wowtype-pre-bin": {
        "file": "wowtype_releases.json",
        "expected": {
            "version": "0.7.19",
            "urls": {
                "x86_64": "https://github.com/Gloridust/WowType/releases/download/v0.7.19/wowtype_0.7.19_ubuntu24.04_amd64.deb",
                "aarch64": "https://github.com/Gloridust/WowType/releases/download/v0.7.19/wowtype_0.7.19_ubuntu24.04_arm64.deb",
            },
        },
    },
    # awsl1414/mm3a-studio 尚未推送首个 v1.0.0 Release tag，此处暂用与 W119A
    # 发布流水线资产命名结构等价的 GitHub Releases JSON 夹具；待首次发版后可替换或自动生效。
    "mm3a-studio-bin": {
        "file": "mm3a_studio_release_latest.json",
        "expected": {
            "version": "1.0.0",
            "urls": {
                "x86_64": "https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0/MM3A-Studio-v1.0.0-x86_64.pkg.tar.zst",
                "aarch64": "https://github.com/awsl1414/mm3a-studio/releases/download/v1.0.0/MM3A-Studio-v1.0.0-aarch64.pkg.tar.zst",
            },
        },
    },
    # 结构等价桩：待首个预览版 Release 发布后可替换为真实抓包。
    # 夹具前置 draft prerelease 与 stable release，验证选择器只采最新非草稿预发布。
    "mm3a-studio-pre-bin": {
        "file": "mm3a_studio_releases_prerelease.json",
        "expected": {
            "version": "1.1.0_rc.2",
            "urls": {
                "x86_64": "https://github.com/awsl1414/mm3a-studio/releases/download/v1.1.0-rc.2/MM3A-Studio-v1.1.0-rc.2-x86_64.pkg.tar.zst",
                "aarch64": "https://github.com/awsl1414/mm3a-studio/releases/download/v1.1.0-rc.2/MM3A-Studio-v1.1.0-rc.2-aarch64.pkg.tar.zst",
            },
        },
    },
}


def _package_config(name: str) -> PackageConfig:
    packages: list[PackageConfig] = load_packages(
        _PROJECT_ROOT / "configs" / "packages.toml"
    )
    return next(p for p in packages if p.name == name)


async def _collect(
    name: str,
    source: dict[str, Any],
    hashes: dict[str, dict[str, str] | None] | None = None,
) -> PackageService:
    """按真实包定义播种 → 加载 registry → 用真实响应构造服务并采集一次"""
    config = _package_config(name)
    await sync_packages_from_config([config])
    registry, _pkgs = await load_registry_from_db(_APP_CONFIG)
    fetcher = FakeFetcher(
        text=_fixture(source["file"]), head=source.get("head"), hashes=hashes
    ).as_fetcher()
    service = PackageService(fetcher, registry)
    await service.collect_version(name)
    return service


@pytest.mark.usefixtures("db")
@pytest.mark.parametrize("name", sorted(_SOURCES))
async def test_pipeline_collects_from_packages_toml(name: str) -> None:
    """真实包配置 + 真实上游响应 → 版本与各架构 URL 正确落库，全程不触网"""
    source: dict[str, Any] = _SOURCES[name]
    await _collect(name, source)

    row: PackageVersion = await PackageVersion.get(package__name=name, status="success")
    assert row.version == source["expected"]["version"]
    assert json.loads(row.urls) == source["expected"]["urls"]


@pytest.mark.usefixtures("db")
@pytest.mark.parametrize("name", ["trae", "trae-cn", "zcode"])
async def test_pipeline_persists_server_side_hashes(name: str) -> None:
    """compute_hashes=true 的包：真实配置驱动的采集路径必须把校验和落进快照。

    FakeFetcher 按下载 URL 供值，断言的是「配置开关 → 注册表 → 下载并落库」
    整条链路；只测开关字段本身无法发现注册表透传或落库环节漏接。
    """
    source: dict[str, Any] = _SOURCES[name]
    expected: dict[str, str] = {"b2": "ab" * 32, "sha512": "cd" * 64}
    hashes: dict[str, dict[str, str] | None] = {
        url: expected for url in source["expected"]["urls"].values()
    }
    await _collect(name, source, hashes=hashes)

    row: PackageVersion = await PackageVersion.get(package__name=name, status="success")
    assert json.loads(row.hashes) == {
        arch: expected for arch in source["expected"]["urls"]
    }


@pytest.mark.usefixtures("db")
async def test_pipeline_reuses_row_on_second_collect() -> None:
    """同一响应重复采集不膨胀历史：第二次仍只有一行 success"""
    source: dict[str, Any] = _SOURCES["qingjian"]
    service = await _collect("qingjian", source)
    await service.collect_version("qingjian")
    pkg: Package = await Package.get(name="qingjian")
    assert await PackageVersion.filter(package=pkg, status="success").count() == 1


@pytest.mark.usefixtures("db")
async def test_pipeline_records_failure_when_fetch_fails() -> None:
    """版本源抓取失败 → 落 failed 审计行，不写 success"""
    config = _package_config("qingjian")
    await sync_packages_from_config([config])
    registry, _pkgs = await load_registry_from_db(_APP_CONFIG)
    service = PackageService(FakeFetcher(text=None).as_fetcher(), registry)

    with pytest.raises(RuntimeError):
        await service.collect_version("qingjian")
    pkg: Package = await Package.get(name="qingjian")
    assert await PackageVersion.filter(package=pkg, status="failed").count() == 1
    assert await PackageVersion.filter(package=pkg, status="success").count() == 0


@pytest.mark.usefixtures("db")
@pytest.mark.parametrize(
    ("tag", "expected_version"),
    [
        ("v1.0.0-rc.1", "1.0.0_rc.1"),
        ("v1.1.0-rc.2", "1.1.0_rc.2"),
        ("v1.1.0-rc.10", "1.1.0_rc.10"),
    ],
)
async def test_mm3a_pre_normalizes_rc_tags(
    tag: str, expected_version: str
) -> None:
    """mm3a-studio-pre-bin：唯一 vX.Y.Z-rc.N 标签归一化为无连字符的 Pacman pkgver"""
    payload = [
        {
            "tag_name": tag,
            "draft": False,
            "prerelease": True,
            "assets": [
                {
                    "name": f"MM3A-Studio-{tag}-x86_64.pkg.tar.zst",
                    "browser_download_url": (
                        f"https://github.com/awsl1414/mm3a-studio/releases/download/"
                        f"{tag}/MM3A-Studio-{tag}-x86_64.pkg.tar.zst"
                    ),
                },
                {
                    "name": f"MM3A-Studio-{tag}-aarch64.pkg.tar.zst",
                    "browser_download_url": (
                        f"https://github.com/awsl1414/mm3a-studio/releases/download/"
                        f"{tag}/MM3A-Studio-{tag}-aarch64.pkg.tar.zst"
                    ),
                },
            ],
        }
    ]
    config = _package_config("mm3a-studio-pre-bin")
    await sync_packages_from_config([config])
    registry, _pkgs = await load_registry_from_db(_APP_CONFIG)
    fetcher = FakeFetcher(text=json.dumps(payload)).as_fetcher()
    service = PackageService(fetcher, registry)
    await service.collect_version("mm3a-studio-pre-bin")

    row: PackageVersion = await PackageVersion.get(
        package__name="mm3a-studio-pre-bin", status="success"
    )
    assert row.version == expected_version
    assert "-" not in row.version


@pytest.mark.usefixtures("db")
@pytest.mark.parametrize(
    "tag",
    [
        "v1.1.0-alpha.1",
        "v1.1.0-beta.1",
        "v1.1.0-rc.0",
        "v1.1.0",
    ],
)
async def test_mm3a_pre_rejects_non_rc_tags(tag: str) -> None:
    """mm3a-studio-pre-bin：非 vX.Y.Z-rc.N（N >= 1）标签必须 fail-loud"""
    payload = [
        {
            "tag_name": tag,
            "draft": False,
            "prerelease": True,
            "assets": [
                {
                    "name": f"MM3A-Studio-{tag}-x86_64.pkg.tar.zst",
                    "browser_download_url": (
                        f"https://github.com/awsl1414/mm3a-studio/releases/download/"
                        f"{tag}/MM3A-Studio-{tag}-x86_64.pkg.tar.zst"
                    ),
                },
                {
                    "name": f"MM3A-Studio-{tag}-aarch64.pkg.tar.zst",
                    "browser_download_url": (
                        f"https://github.com/awsl1414/mm3a-studio/releases/download/"
                        f"{tag}/MM3A-Studio-{tag}-aarch64.pkg.tar.zst"
                    ),
                },
            ],
        }
    ]
    config = _package_config("mm3a-studio-pre-bin")
    await sync_packages_from_config([config])
    registry, _pkgs = await load_registry_from_db(_APP_CONFIG)
    fetcher = FakeFetcher(text=json.dumps(payload)).as_fetcher()
    service = PackageService(fetcher, registry)

    with pytest.raises(CollectFailedError):
        await service.collect_version("mm3a-studio-pre-bin")
    pkg: Package = await Package.get(name="mm3a-studio-pre-bin")
    assert await PackageVersion.filter(package=pkg, status="failed").count() == 1
    assert await PackageVersion.filter(package=pkg, status="success").count() == 0


def test_every_package_has_offline_coverage() -> None:
    """新增包必须补离线夹具，否则本测试失败。

    补法：在 ``_SOURCES`` 增加一项——抓一份真实上游响应存到 ``tests/fixtures/``，
    需要从安装包提取版本时再存真实 deb 头部；写清期望的版本与各架构 URL。
    """
    uncovered: set[str] = DEFAULT_PACKAGE_NAMES - set(_SOURCES)
    assert uncovered == set(), (
        f"以下包缺少离线采集测试：{sorted(uncovered)}；"
        "请在 tests/test_collect_pipeline.py 的 _SOURCES 中补充"
    )
