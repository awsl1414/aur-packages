"""包查询相关枚举"""

from enum import Enum


class ArchEnum(Enum):
    """支持的 CPU 架构"""

    X86_64 = "x86_64"
    AARCH64 = "aarch64"
    LOONG64 = "loong64"
    RISCV64 = "riscv64"
    ANY = "any"


class HashAlgorithmEnum(Enum):
    """校验和算法：取值与 PKGBUILD 的 ``<algo>sums`` 字段前缀一致

    与 ``aur-auto-update`` 的算法集合必须同步：服务端算出的算法若不在写入方可用的
    集合内，消费方就取不到值、只能回退下载，分流失去意义。
    """

    B2 = "b2"
    SHA512 = "sha512"
    SHA256 = "sha256"
