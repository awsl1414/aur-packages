"""aur_metadata.api.v1.packages 路由测试：异常 → 业务码映射。

直接调用路由处理函数（绕过 FastAPI 依赖注入），用 Fake 服务控制异常，验证
GET 的 PackageNotFoundError / DataNotReadyError 与 refresh 的
PackageNotFoundError / CollectThrottledError / RuntimeError 分别映射到对应业务码。
"""


from typing import Any, cast

import pytest

from aur_metadata.api.v1.packages import (
    get_package,
    list_packages,
    refresh_package,
    reload_packages,
)
from aur_metadata.response import ApiResponse, BizError, ErrorCode
from aur_metadata.schemas import PackageInfo
from aur_metadata.services.package_service import (
    CollectThrottledError,
    DataNotReadyError,
    PackageNotFoundError,
    PackageService,
)
from aur_metadata.services.schedule_service import ScheduleService


class FakePackageService:
    """可控 PackageService：按预设行为驱动 get_package / list_packages"""

    def __init__(
        self,
        *,
        info: PackageInfo | None = None,
        error: Exception | None = None,
        names: list[str] | None = None,
    ) -> None:
        self._info = info
        self._error = error
        self._names = names or []

    async def list_packages(self) -> list[str]:
        return self._names

    async def get_info(self, name: str) -> PackageInfo:
        if self._error is not None:
            raise self._error
        assert self._info is not None
        return self._info


class FakeScheduleService:
    """可控服务桩：驱动 refresh_package（collect_version_now）与 reload_packages"""

    def __init__(
        self,
        *,
        info: PackageInfo | None = None,
        error: Exception | None = None,
        names: list[str] | None = None,
    ) -> None:
        self._info = info
        self._error = error
        self._names = names or []

    async def collect_version_now(self, name: str) -> PackageInfo:
        if self._error is not None:
            raise self._error
        assert self._info is not None
        return self._info

    async def reload(self) -> list[str]:
        return self._names


def _info() -> PackageInfo:
    return PackageInfo(
        name="qq", version="1.0.0", urls={"x86_64": "u"}
    )


def _svc_pkg(**kw: Any) -> PackageService:
    return cast(PackageService, FakePackageService(**kw))


def _svc_sched(**kw: Any) -> ScheduleService:
    return cast(ScheduleService, FakeScheduleService(**kw))


def _svc_refresh(**kw: Any) -> PackageService:
    """refresh_package 直连 PackageService（collect_version_now），桩鸭子类型同构"""
    return cast(PackageService, FakeScheduleService(**kw))


# ── list / reload 成功 ──────────────────────────────────────────────────────


async def test_list_packages_ok() -> None:
    resp = await list_packages(_svc_pkg(names=["qq", "wechat"]))
    assert resp.code == 0
    assert resp.data is not None and resp.data.packages == ["qq", "wechat"]


async def test_reload_ok() -> None:
    resp = await reload_packages(_svc_sched(names=["qq"]))
    assert resp.code == 0
    assert resp.data is not None and resp.data.packages == ["qq"]


# ── get_package 异常映射 ─────────────────────────────────────────────────────


async def test_get_package_not_found() -> None:
    svc = _svc_pkg(error=PackageNotFoundError("qq"))
    with pytest.raises(BizError) as exc:
        await get_package("qq", service=svc)
    assert exc.value.code == ErrorCode.PACKAGE_NOT_FOUND


async def test_get_package_data_not_ready() -> None:
    svc = _svc_pkg(error=DataNotReadyError("qq"))
    with pytest.raises(BizError) as exc:
        await get_package("qq", service=svc)
    assert exc.value.code == ErrorCode.DATA_NOT_READY


async def test_get_package_success() -> None:
    svc = _svc_pkg(info=_info())
    resp = await get_package("qq", service=svc)
    assert resp.code == 0
    assert resp.data is not None and resp.data.version == "1.0.0"


@pytest.mark.parametrize(
    ("compute_hashes", "hashes"),
    [(True, {"x86_64": {"b2": "ab", "sha512": "cd"}}), (False, None)],
)
async def test_get_package_projects_hashes_expected(
    compute_hashes: bool, hashes: dict[str, dict[str, str]] | None
) -> None:
    """hashes_expected 由 compute_hashes 投影，且不被响应模型过滤

    hashes 仍是现状：开启且有值时有值、关闭时为 null。两者由同一开关决定，
    不会出现「声称承诺却不返回」或反过来的矛盾组合。
    """
    info = PackageInfo(
        name="qq",
        version="1.0.0",
        urls={"x86_64": "u"},
        hashes=hashes,
        hashes_expected=compute_hashes,
    )
    resp = await get_package("qq", service=_svc_pkg(info=info))

    # 过一遍 response_model 的校验与序列化，确认字段未被过滤
    body = ApiResponse[PackageInfo].model_validate(resp.model_dump()).model_dump()
    assert body["data"]["hashes_expected"] is compute_hashes
    assert body["data"]["hashes"] == hashes


# ── refresh_package 异常映射 ────────────────────────────────────────────────


async def test_refresh_not_found() -> None:
    svc = _svc_refresh(error=PackageNotFoundError("qq"))
    with pytest.raises(BizError) as exc:
        await refresh_package("qq", service=svc)
    assert exc.value.code == ErrorCode.PACKAGE_NOT_FOUND


async def test_refresh_throttled() -> None:
    svc = _svc_refresh(error=CollectThrottledError("qq"))
    with pytest.raises(BizError) as exc:
        await refresh_package("qq", service=svc)
    assert exc.value.code == ErrorCode.TOO_MANY_REQUESTS


async def test_refresh_upstream_error() -> None:
    svc = _svc_refresh(error=RuntimeError("upstream down"))
    with pytest.raises(BizError) as exc:
        await refresh_package("qq", service=svc)
    assert exc.value.code == ErrorCode.UPSTREAM_ERROR


async def test_refresh_success() -> None:
    svc = _svc_refresh(info=_info())
    resp = await refresh_package("qq", service=svc)
    assert resp.code == 0
    assert resp.data is not None and resp.data.version == "1.0.0"
