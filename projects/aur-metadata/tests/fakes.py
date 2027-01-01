"""测试用桩：可控解析器、Fetcher 与 registry 构造，避免真实网络。

放普通模块而非 conftest，便于测试用绝对导入（``from tests.fakes import ...``）复用。
"""


import asyncio
import gzip
import io
import lzma
import tarfile
from pathlib import Path
from typing import cast

import zstandard

from aur_metadata.config import (
    AppConfig,
    DatabaseConfig,
    GithubConfig,
    HttpConfig,
    QQConfig,
    SchedulerConfig,
    ServerConfig,
)
from aur_metadata.constants import ArchEnum
from aur_metadata.fetcher import Fetcher
from aur_metadata.parsers.base import BaseParser
from aur_metadata.registry import PackageEntry, PackageRegistry

# 仓库自带 packages.toml 的包名全集。多处测试断言 seeder / registry 与配置同步，
# 共用一份，避免新增包时漏改某个文件导致断言与实际配置漂移。
DEFAULT_PACKAGE_NAMES: set[str] = {
    "navicat",
    "bt-dualboot-ng",
    "trae",
    "trae-sg",
    "trae-us",
    "trae-cn",
    "zen-browser",
    "zcode",
    "rustmusic",
    "solomd",
    "qingjian",
    "wechat-devtools-linux",
    "antigravity-server-beta",
    "easytier-pre-bin",
    "easytier-gui-pre-bin",
    "easytier-nightly-bin",
    "easytier-gui-nightly-bin",
    "wowtype-pre-bin",
    "mm3a-studio-bin",
    "mm3a-studio-pre-bin",
}


def make_app_config() -> AppConfig:
    """构造测试用 AppConfig：合理默认值，QQ 签名等网络参数仅为占位"""
    return AppConfig(
        server=ServerConfig(host="127.0.0.1", port=8000),
        http=HttpConfig(
            user_agent="test-agent",
            default_timeout=5.0,
            chunk_size=1024,
            log_body_max_length=200,
            retry_max_attempts=1,
            retry_backoff_seconds=0.0,
        ),
        qq=QQConfig(
            origin="https://im.qq.com",
            cookie_url="https://im.qq.com/index/",
            sign_url="https://im.qq.com/sign",
            oidb_command="0x9b8e",
            oidb_service_type=1,
        ),
        database=DatabaseConfig(sqlite_path=Path("test.db")),
        github=GithubConfig(token=None),
        scheduler=SchedulerConfig(
            enabled=True,
            timezone="Asia/Shanghai",
            jitter_seconds=0,
            min_collect_interval_seconds=300,
            run_on_startup=False,
        ),
    )


class FakeParser(BaseParser):
    """可控解析器：绕开 QQ 真实网络签名，用于采集/查询编排单测。

    ``resolve_raw_url`` 行为由构造参数决定：
    - 默认（``signed_by_arch=None`` 且 ``raise_on_resolve=False``）：恒等返回，
      模拟无需签名的源（download_urls == urls）；
    - ``signed_by_arch`` 提供映射：按架构返回签名链接，缺 key 返回 None
      （模拟该架构签名失败）；
    - ``raise_on_resolve=True``：抛异常（模拟签名 RPC 故障，服务层应吞掉）。
    """

    def __init__(
        self,
        version: str | None = "1.0.0",
        url_by_arch: dict[str, str] | None = None,
        app_config: AppConfig | None = None,
        signed_by_arch: dict[str, str] | None = None,
        raise_on_resolve: bool = False,
    ) -> None:
        super().__init__(app_config or make_app_config())
        self._version = version
        self._url_by_arch = url_by_arch or {}
        self._signed_by_arch = signed_by_arch
        self._raise_on_resolve = raise_on_resolve

    def parse_version(self, response_data: str) -> str | None:
        return self._version

    def parse_url(self, arch: ArchEnum | str, response_data: str) -> str | None:
        return self._url_by_arch.get(self._arch_value(arch))

    async def resolve_raw_url(self, arch: ArchEnum | str, raw_url: str) -> str | None:
        if self._raise_on_resolve:
            raise RuntimeError("模拟签名 RPC 异常")
        if self._signed_by_arch is None:
            return raw_url
        return self._signed_by_arch.get(self._arch_value(arch))


class FakeFetcher:
    """可控 Fetcher：fetch_text 返回预设文本，fetch_head 返回预设头部字节。

    - ``text=None`` 模拟版本源抓取失败；传 dict 时按 URL 精确匹配
      （多包共用一份 fetcher 时用，未命中的 URL 视为抓取失败）
    - ``delay``/``entered`` 用于放大锁持有窗口的并发测试（替代基于 sleep 的时序假设）
    - ``text_calls``/``head_calls``/``hash_calls`` 计数，断言是否触网
    - ``hashes`` 为 fetch_hashes 的预设结果：bytes 对所有 URL 一视同仁；
      dict 按 URL 精确匹配（值 None 模拟该架构下载失败）；None 模拟失败

    与 ``Fetcher`` 同构（鸭子类型），注入 PackageService 时需用 ``as_fetcher()`` 转换。
    """

    def __init__(
        self,
        text: str | dict[str, str] | None = "",
        delay: float = 0.0,
        entered: asyncio.Event | None = None,
        head: bytes | dict[str, bytes] | None = None,
        hashes: dict[str, dict[str, str] | None] | None = None,
    ) -> None:
        self._text = text
        self._delay = delay
        self._entered = entered
        # fetch_head 预设：bytes 对所有 URL 一视同仁；dict 按 URL 精确匹配；
        # None 模拟头部下载失败
        self._head = head
        self._hashes = hashes
        self.text_calls: int = 0
        self.head_calls: int = 0
        self.hash_calls: int = 0

    async def fetch_text(
        self, url: str, headers: dict[str, str] | None = None
    ) -> str | None:
        self.text_calls += 1
        if self._entered is not None:
            self._entered.set()
        if self._delay > 0:
            await asyncio.sleep(self._delay)
        if isinstance(self._text, dict):
            return self._text.get(url)
        return self._text

    async def fetch_head(self, url: str, max_bytes: int) -> bytes | None:
        self.head_calls += 1
        if self._head is None:
            return None
        if isinstance(self._head, dict):
            return self._head.get(url)
        return self._head[:max_bytes]

    async def fetch_hashes(self, url: str) -> dict[str, str] | None:
        self.hash_calls += 1
        if self._hashes is None:
            return None
        return self._hashes.get(url)

    def as_fetcher(self) -> Fetcher:
        """伪装成 Fetcher 供 PackageService 使用（ty 兼容）。"""
        return cast(Fetcher, self)


def build_deb(
    version: str = "3.14.0-7681",
    compression: str = "xz",
    control_name: str = "./control",
    tar_padding: int = 0,
) -> bytes:
    """构造最小合法 deb（ar + debian-binary + control.tar.<compression>）。

    用于版本提取相关测试；``compression`` 支持 xz/gz/zst/plain，
    ``control_name`` 可改为 ``control``（无 ``./`` 前缀变体）；
    ``tar_padding`` 在 tar 末尾追加零字节（构造解压炸弹用例）。
    """
    control = (
        f"Package: test\nVersion: {version}\nArchitecture: amd64\n"
        "Maintainer: t <t@example.com>\n"
    ).encode()
    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w") as tf:
        info = tarfile.TarInfo(control_name)
        info.size = len(control)
        tf.addfile(info, io.BytesIO(control))
    tar_bytes: bytes = tar_buf.getvalue() + b"\x00" * tar_padding

    if compression == "gz":
        payload, member = gzip.compress(tar_bytes), "control.tar.gz"
    elif compression == "xz":
        payload, member = lzma.compress(tar_bytes), "control.tar.xz"
    elif compression == "zst":
        payload, member = (
            zstandard.ZstdCompressor().compress(tar_bytes),
            "control.tar.zst",
        )
    elif compression == "plain":
        payload, member = tar_bytes, "control.tar"
    else:
        raise ValueError(f"不支持的测试压缩格式: {compression}")

    out = io.BytesIO()
    out.write(b"!<arch>\n")

    def _add_member(name: str, body: bytes) -> None:
        # ar 成员头 60 字节：name[16] date[12] uid[6] gid[6] mode[8] size[10] magic[2]；
        # 名字以 / 结尾为 padding，内容按 2 字节对齐
        header = "{:<16}{:<12}{:<6}{:<6}{:<8}{:<10}".format(
            f"{name}/", "0", "0", "0", "100644", str(len(body))
        ).encode()
        out.write(header + b"\x60\n")
        out.write(body)
        if len(body) % 2:
            out.write(b"\n")

    _add_member("debian-binary", b"2.0\n")
    _add_member(member, payload)
    return out.getvalue()


def make_qq_registry(
    archs: list[ArchEnum],
    version: str | None = "1.0.0",
    signed_by_arch: dict[str, str] | None = None,
    raise_on_resolve: bool = False,
    parser: BaseParser | None = None,
    compute_hashes: bool = False,
) -> PackageRegistry:
    """构造单包 'qq' 的 registry：archs 决定可解析架构，每架构 URL 自动派生。

    ``signed_by_arch`` / ``raise_on_resolve`` 透传给 FakeParser，控制
    ``resolve_raw_url`` 的签名模拟行为（见其 docstring）；``compute_hashes``
    决定采集是否下载安装包计算校验和。抽出共享构造，避免 package_service /
    schedule 两个测试文件各自重复构建 PackageEntry + PackageRegistry（结构变更
    只需改一处）。
    """
    url_by_arch: dict[str, str] = {a.value: f"https://x/{a.value}.deb" for a in archs}
    entry = PackageEntry(
        name="qq",
        parser=parser
        or FakeParser(
            version,
            url_by_arch,
            signed_by_arch=signed_by_arch,
            raise_on_resolve=raise_on_resolve,
        ),
        fetch_url="https://x/cfg",
        archs=archs,
        compute_hashes=compute_hashes,
    )
    reg = PackageRegistry()
    reg.replace_all([entry])
    return reg
