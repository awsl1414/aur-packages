"""校验和计算工具：一次读取同时产出全部受支持算法。

服务端只在包声明 ``compute_hashes`` 时使用本模块，由 ``Fetcher.fetch_hashes``
在流式下载中按块喂入。
"""

import hashlib
from collections.abc import Callable
from typing import Protocol

from aur_metadata.constants import HashAlgorithmEnum


class _Hash(Protocol):
    def update(self, data: bytes, /) -> None: ...
    def hexdigest(self) -> str: ...


# ``b2`` 取 BLAKE2b 默认的 64 字节摘要，与 aur-auto-update 的 calculate_file_hash
# 一致；字段名到 hashlib 构造器的映射即两侧的算法契约，新增算法须同时改写入方。
_FACTORIES: dict[str, Callable[[], _Hash]] = {
    HashAlgorithmEnum.B2.value: hashlib.blake2b,
    HashAlgorithmEnum.SHA512.value: hashlib.sha512,
    HashAlgorithmEnum.SHA256.value: hashlib.sha256,
}

SUPPORTED_ALGORITHMS: tuple[str, ...] = tuple(_FACTORIES)


def new_hashers() -> dict[str, _Hash]:
    """为一轮读取构造全部算法的哈希对象。

    重试时必须重建：失败的尝试可能已喂入部分字节，复用对象会算出错误摘要。
    """
    return {algo: factory() for algo, factory in _FACTORIES.items()}
