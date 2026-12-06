"""通用响应模型"""

from pydantic import BaseModel


class PackageList(BaseModel):
    """已注册包名列表"""

    packages: list[str]


class PackageInfo(BaseModel):
    """包信息：版本号 + 各架构下载 URL（原始 / 实时可下载）+ 可选校验和

    - ``urls``：原始下载 URL，写入 PKGBUILD ``source_<arch>=()`` 的稳定链接，
      永久有效、不携带任何鉴权参数；
    - ``download_urls``：查询时实时生成的**可直接下载** URL（如 QQ 经 GetSign
      换取的临时签名链接，会过期）。值为 ``None`` 表示该架构签名失败；
      整个字段为空 dict 表示本响应未提供实时链接（如 refresh 路径），
      此时消费方应回退 ``urls`` 或自行完成鉴权；
    - ``hashes``：``{架构: {算法: 小写十六进制}}``，仅 ``packages.toml`` 声明
      ``compute_hashes = true`` 的包提供，``None`` 表示本服务默认不计算校验和或本轮
      全部架构失败。缺少某架构表示该架构本轮计算失败，消费方对缺失部分回退下载计算；
    - ``hashes_expected``：包级期望值，``true`` 表示该包声明了 ``compute_hashes = true``、
      本服务承诺在快照中提供校验和。它只陈述「本服务是否承诺提供校验和」这一事实，
      不编码计算发生在哪一侧或由哪个进程产生；与 ``hashes`` 的实际值无关，因此
      全部架构计算失败时仍为 ``true``，消费方据此区分「按设计本地计算」与
      「服务端应给未给」。
    """

    name: str
    version: str
    urls: dict[str, str]
    download_urls: dict[str, str | None] = {}
    hashes: dict[str, dict[str, str]] | None = None
    hashes_expected: bool = False
