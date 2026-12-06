"""Fetcher.fetch_hashes 单测：整包流式读取与三算法一次产出。

用 httpx.MockTransport 替换网络层，校验和以 hashlib 对同一字节独立计算后比对，
不手写常量。
"""

import gzip
import hashlib

import httpx
import pytest

from aur_metadata.config import HttpConfig
from aur_metadata.fetcher import Fetcher
from aur_metadata.utils.hash import SUPPORTED_ALGORITHMS
from tests.fakes import make_app_config

_BODY: bytes = bytes(range(256)) * 32


def _make_fetcher(handler, max_attempts: int = 1) -> tuple[Fetcher, list[int]]:
    calls: list[int] = [0]

    def counting_handler(request: httpx.Request) -> httpx.Response:
        calls[0] += 1
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(counting_handler))
    base = make_app_config().http
    http_config = HttpConfig(
        user_agent=base.user_agent,
        default_timeout=base.default_timeout,
        chunk_size=base.chunk_size,
        log_body_max_length=base.log_body_max_length,
        retry_max_attempts=max_attempts,
        retry_backoff_seconds=0.0,
    )
    return Fetcher(client, http_config), calls


async def test_fetch_hashes_covers_all_algorithms() -> None:
    """一次读取返回全部受支持算法，值等于对完整响应体独立计算的结果"""
    f, calls = _make_fetcher(lambda request: httpx.Response(200, content=_BODY))

    result = await f.fetch_hashes("https://x/app.deb")

    assert result is not None
    assert set(result) == set(SUPPORTED_ALGORITHMS)
    assert result["b2"] == hashlib.blake2b(_BODY).hexdigest()
    assert result["sha512"] == hashlib.sha512(_BODY).hexdigest()
    assert result["sha256"] == hashlib.sha256(_BODY).hexdigest()
    assert calls[0] == 1


async def test_fetch_hashes_404_returns_none_without_retry() -> None:
    """确定性失败（404）不重试，返回 None 由调用方按架构降级"""
    f, calls = _make_fetcher(
        lambda request: httpx.Response(404, text="missing"), max_attempts=2
    )

    assert await f.fetch_hashes("https://x/app.deb") is None
    assert calls[0] == 1


class _Wire(httpx.AsyncByteStream):
    """按固定分块吐字节的响应流，用于模拟线上压缩传输。"""

    def __init__(self, data: bytes) -> None:
        self._data = data

    async def __aiter__(self):
        for i in range(0, len(self._data), 64):
            yield self._data[i : i + 64]


async def test_fetch_hashes_requests_identity_encoding() -> None:
    """显式请求 identity：makepkg/aria2c 落盘的是原始字节，校验和必须对得上"""
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(200, content=_BODY)

    f, _ = _make_fetcher(handler)

    assert await f.fetch_hashes("https://x/app.deb") is not None
    assert seen["accept-encoding"] == "identity"


async def test_fetch_hashes_hashes_wire_bytes_when_server_compresses() -> None:
    """服务端无视 identity 仍压缩时，哈希线上原始字节而非解压后的内容

    aiter_bytes 会自动解压，用它算出的摘要对应「解压后文件」，写进 PKGBUILD 后
    makepkg 对照磁盘字节校验必然失败。
    """
    wire = gzip.compress(_BODY)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            stream=_Wire(wire),
            headers={"Content-Encoding": "gzip"},
        )

    f, _ = _make_fetcher(handler)

    result = await f.fetch_hashes("https://x/app.deb")

    assert result is not None
    assert result["sha256"] == hashlib.sha256(wire).hexdigest()
    assert result["sha256"] != hashlib.sha256(_BODY).hexdigest()


async def test_fetch_hashes_identity_headers_hash_body() -> None:
    """服务端回 identity（无 Content-Encoding）时哈希内容就是响应体"""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=_Wire(_BODY))

    f, _ = _make_fetcher(handler)

    result = await f.fetch_hashes("https://x/app.deb")

    assert result is not None
    assert result["sha256"] == hashlib.sha256(_BODY).hexdigest()


async def test_fetch_hashes_retry_rebuilds_digest() -> None:
    """瞬时错误重试后结果只覆盖成功那次读取的字节

    第一次尝试先吐出部分字节再断开，模拟「哈希对象已被喂入半截数据」。若实现把
    哈希对象建在重试循环外，残留字节会污染摘要；只有每次尝试重建才对。
    """
    state: list[int] = [0]

    class _Broken(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"partial-bytes-that-would-pollute-the-digest"
            raise httpx.RemoteProtocolError("连接中断")

    def handler(request: httpx.Request) -> httpx.Response:
        state[0] += 1
        if state[0] == 1:
            return httpx.Response(200, stream=_Broken())
        return httpx.Response(200, stream=_Wire(_BODY))

    f, calls = _make_fetcher(handler, max_attempts=2)

    result = await f.fetch_hashes("https://x/app.deb")

    assert calls[0] == 2
    assert result is not None
    assert result["sha256"] == hashlib.sha256(_BODY).hexdigest()


async def test_fetch_hashes_streams_in_chunks() -> None:
    """响应体分段到达时摘要仍覆盖全部字节（分块边界不影响结果）"""
    chunks = [b"abc", b"def", b"ghi"]

    async def body():
        for chunk in chunks:
            yield chunk

    f, _ = _make_fetcher(lambda request: httpx.Response(200, content=body()))

    result = await f.fetch_hashes("https://x/app.deb")

    assert result is not None
    assert result["sha256"] == hashlib.sha256(b"abcdefghi").hexdigest()


@pytest.mark.parametrize("status", [500, 502])
async def test_fetch_hashes_exhausted_retries_returns_none(status: int) -> None:
    f, calls = _make_fetcher(
        lambda request: httpx.Response(status), max_attempts=2
    )

    assert await f.fetch_hashes("https://x/app.deb") is None
    assert calls[0] == 2
