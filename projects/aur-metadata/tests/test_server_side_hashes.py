"""服务端校验和计算测试：compute_hashes 的采集落库、刷新与降级规则。

FakeFetcher 的 ``fetch_hashes`` 按 URL 返回预设结果，不触网；版本与 URL 仍走
真实的采集编排（FakeParser），校验和链路与生产同构。
"""

import json

from aur_metadata.constants import ArchEnum
from aur_metadata.models import PackageVersion
from aur_metadata.services.package_service import PackageService
from tests.fakes import FakeFetcher, make_qq_registry

_X86_URL = "https://x/x86_64.deb"
_ARM_URL = "https://x/aarch64.deb"
_HASHES_X86: dict[str, str] = {"b2": "b2x", "sha512": "s512x", "sha256": "s256x"}
_HASHES_ARM: dict[str, str] = {"b2": "b2a", "sha512": "s512a", "sha256": "s256a"}
# 桩按 URL 供值，服务端结果按架构键控
_URL_HASHES: dict[str, dict[str, str] | None] = {
    _X86_URL: _HASHES_X86,
    _ARM_URL: _HASHES_ARM,
}
_EXPECTED: dict[str, dict[str, str]] = {"x86_64": _HASHES_X86, "aarch64": _HASHES_ARM}
_ARCHS = [ArchEnum.X86_64, ArchEnum.AARCH64]


def _service(
    hashes: dict[str, dict[str, str] | None] | None,
    *,
    compute_hashes: bool = False,
    signed_by_arch: dict[str, str] | None = None,
) -> tuple[PackageService, FakeFetcher]:
    """构造服务并返回桩 fetcher，便于断言是否发生过下载。"""
    fetcher = FakeFetcher(text="cfg", hashes=hashes)
    registry = make_qq_registry(
        _ARCHS,
        version="1.2.3",
        compute_hashes=compute_hashes,
        signed_by_arch=signed_by_arch,
    )
    return PackageService(fetcher.as_fetcher(), registry), fetcher


async def test_compute_hashes_off_does_not_download(db, make_package) -> None:
    """未开启计算：不下载安装包体，快照 hashes 为 NULL，响应 hashes 为 None"""
    await make_package()
    svc, fetcher = _service(_URL_HASHES)  # 即使桩能返回校验和，也不应被调用

    info = await svc.collect_version("qq")

    assert info.hashes is None
    assert info.hashes_expected is False
    assert fetcher.hash_calls == 0
    row: PackageVersion = await PackageVersion.get(status="success")
    assert row.hashes is None


async def test_compute_hashes_on_persists_all_algorithms(db, make_package) -> None:
    """开启计算：每架构下载一次得到全部算法，随快照落库并出现在查询响应"""
    await make_package()
    svc, fetcher = _service(_URL_HASHES, compute_hashes=True)

    info = await svc.collect_version("qq")

    assert info.hashes == _EXPECTED
    assert info.hashes_expected is True
    assert fetcher.hash_calls == 2
    row: PackageVersion = await PackageVersion.get(status="success")
    assert json.loads(row.hashes or "{}") == _EXPECTED

    # 查询路径只读快照，不再下载
    reread = await svc.get_info("qq")
    assert reread.hashes == _EXPECTED
    assert reread.hashes_expected is True
    assert fetcher.hash_calls == 2


async def test_compute_hashes_recomputed_when_version_unchanged(
    db, make_package
) -> None:
    """版本未变也重算并刷新：滚动发布覆盖同名文件时校验和必须跟着变"""
    await make_package()
    first, _ = _service(_URL_HASHES, compute_hashes=True)
    await first.collect_version("qq")
    row_before: PackageVersion = await PackageVersion.get(status="success")

    changed_by_url: dict[str, dict[str, str] | None] = {
        url: {"b2": f"new::{url}", "sha512": "s", "sha256": "s"}
        for url in _URL_HASHES
    }
    changed = {"x86_64": changed_by_url[_X86_URL], "aarch64": changed_by_url[_ARM_URL]}
    second, fetcher = _service(changed_by_url, compute_hashes=True)
    info = await second.collect_version("qq")

    assert fetcher.hash_calls == 2  # 版本未变仍重新下载
    assert info.hashes == changed
    row_after: PackageVersion = await PackageVersion.get(status="success")
    assert row_after.id == row_before.id  # 复用同一行，不膨胀历史
    assert json.loads(row_after.hashes or "{}") == changed


async def test_single_arch_failure_keeps_collection_successful(
    db, make_package
) -> None:
    """单架构计算失败：采集仍成功，只缺该架构，其版本与 URL 照常提供"""
    await make_package()
    svc, _ = _service({_X86_URL: _HASHES_X86}, compute_hashes=True)

    info = await svc.collect_version("qq")

    assert info.version == "1.2.3"
    assert info.hashes == {"x86_64": _HASHES_X86}
    assert await PackageVersion.filter(status="failed").count() == 0


async def test_all_arch_failure_keeps_version_and_leaves_hashes_empty(
    db, make_package
) -> None:
    """全部架构失败：采集成功，hashes 为空，hashes_expected 仍为 true

    hashes_expected 是包级承诺（``compute_hashes``），与实际是否算成功无关；
    全部失败时仍为 true，消费方才能把回退下载识别为「服务端应给未给」而非按设计。
    """
    await make_package()
    svc, _ = _service(None, compute_hashes=True)

    info = await svc.collect_version("qq")

    assert info.version == "1.2.3"
    assert info.hashes is None
    assert info.hashes_expected is True
    assert await PackageVersion.filter(status="success").count() == 1
    assert await PackageVersion.filter(status="failed").count() == 0


async def test_resolve_failure_skips_that_arch(db, make_package) -> None:
    """签名/解析链接失败按架构降级，不影响其余架构计算"""
    await make_package()
    svc, fetcher = _service(
        _URL_HASHES,
        compute_hashes=True,
        signed_by_arch={"x86_64": _X86_URL},
    )

    info = await svc.collect_version("qq")

    # aarch64 无签名映射 → resolve 返回 None → 跳过该架构
    assert info.hashes == {"x86_64": _HASHES_X86}
    assert info.hashes_expected is True
    assert fetcher.hash_calls == 1


async def test_turning_switch_off_hides_persisted_hashes(db, make_package) -> None:
    """开关关闭后，旧快照里残留的 hashes 不得再出现在查询响应

    配置从 true 改回 false 时，seeder 只改 packages.compute_hashes，不碰历史快照；
    下一轮采集到来前快照里仍有值。若查询照旧返回，消费方会拿过期快照跳过下载。
    """
    await make_package()
    on, _ = _service(_URL_HASHES, compute_hashes=True)
    await on.collect_version("qq")

    off, _ = _service(_URL_HASHES, compute_hashes=False)
    info = await off.get_info("qq")

    assert info.version == "1.2.3"
    assert info.urls
    assert info.hashes is None
    assert info.hashes_expected is False


async def test_resolve_exception_degrades_that_arch(db, make_package) -> None:
    """签名 RPC 抛异常按架构降级，不得让整包采集失败"""
    await make_package()
    fetcher = FakeFetcher(text="cfg", hashes=_URL_HASHES)
    registry = make_qq_registry(
        _ARCHS, version="1.2.3", compute_hashes=True, raise_on_resolve=True
    )
    svc = PackageService(fetcher.as_fetcher(), registry)

    info = await svc.collect_version("qq")

    assert info.version == "1.2.3"
    assert info.hashes is None
    assert fetcher.hash_calls == 0
    assert await PackageVersion.filter(status="failed").count() == 0


async def test_urls_and_hashes_share_one_snapshot(db, make_package) -> None:
    """同一快照的 version/urls/hashes 来自同一轮采集，值即本轮结果"""
    await make_package()
    svc, _ = _service(_URL_HASHES, compute_hashes=True)

    info = await svc.collect_version("qq")

    assert set(info.hashes or {}) == set(info.urls)
    assert info.hashes == _EXPECTED
    assert info.version == "1.2.3"
