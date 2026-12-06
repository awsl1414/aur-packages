"""metadata API 统一响应解析器

数据源：``aur-metadata`` 项目的 ``GET /api/v1/packages/{name}`` 接口。
所有上游（QQ / Navicat / Trae / Zen / PyPI）的源解析均在 metadata 服务端完成，
客户端只消费统一 JSON 结构::

    {
      "code": 0,
      "message": "ok",
      "data": {
        "name": "qq",
        "version": "3.2.31_260710",
        "urls":            { "<arch>": "<原始未签名下载 URL>" },
        "download_urls":   { "<arch>": "<实时可下载 URL or null>" },
        "hashes":          { "<arch>": { "<algo>": "<hex>" } } | null,
        "hashes_expected": true | false
      }
    }

``urls`` 为写入 PKGBUILD ``source_<arch>=()`` 的原始链接（如 QQ 的未签名 deb
链接，签名动作由 PKGBUILD 的 DLAGENTS 在 makepkg 阶段独立完成）。
``download_urls`` 为 metadata 服务端查询时实时生成的可直接下载链接（如 QQ 经
GetSign 签名的临时链接，会过期；值为 null 表示该架构签名失败），仅供客户端
下载使用，禁止写入 PKGBUILD。

``hashes`` 为可选的架构 → 算法 → 校验和，只有服务端声明 ``compute_hashes``
的包才提供。缺失表示本响应没有校验和（包未开启、该架构计算失败，或只提供了
其他算法），此时客户端下载安装包后本地计算。

``hashes_expected`` 表示服务端是否承诺为本包提供校验和，缺失按 ``false`` 处理
（旧服务端）。它只用于区分回退下载的性质——承诺却缺失属异常，需要告警——不参与
取数决策：取数只看 ``hashes`` 里有没有生效算法的值。
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ParsedPackage:
    """metadata API 解析结果。

    - ``version``：语义化版本号
    - ``urls``：``{arch_value: 原始未签名 URL}``，写入 PKGBUILD ``source_<arch>=()``
    - ``download_urls``：``{arch_value: 实时可下载 URL}``，已过滤掉 None/空值；
      下载路径优先使用（QQ 等鉴权源必需），为空字典时回退 ``urls``
    - ``hashes``：``{arch_value: {algo: hex}}``，服务端已计算的校验和；为空字典表示
      没有可用值，客户端按生效算法取不到时下载安装包本地计算
    - ``hashes_expected``：服务端是否承诺提供校验和，用于区分回退下载属异常还是
      按设计本地计算；缺失按 ``False``
    """

    version: str
    urls: dict[str, str]
    download_urls: dict[str, str]
    hashes: dict[str, dict[str, str]] = field(default_factory=dict)
    hashes_expected: bool = False


class ApiParser:
    """metadata API 统一响应解析器。

    一次 ``parse`` 返回完整的 ``ParsedPackage``，避免版本/URL/hash 分别解析时
    重复解码同一响应。
    """

    @staticmethod
    def _clean_str_dict(raw: Any) -> dict[str, str]:
        """过滤 ``{arch: value}`` 中键/值非字符串或值为空的条目。"""
        if not isinstance(raw, dict):
            return {}
        return {
            arch: value
            for arch, value in raw.items()
            if isinstance(arch, str) and isinstance(value, str) and value
        }

    @classmethod
    def _parse_hashes(cls, raw: Any) -> dict[str, dict[str, str]]:
        """解析可选的 ``{arch: {algo: hex}}``，逐层丢弃非法条目。

        ``hashes`` 是增量字段：缺失、为 null 或形态不符都只表示「没有服务端校验和」，
        不构成响应契约违规——校验和本来就有本地计算的回退路径。
        """
        if not isinstance(raw, dict):
            return {}
        parsed: dict[str, dict[str, str]] = {}
        for arch, by_algo in raw.items():
            if not isinstance(arch, str):
                continue
            cleaned = cls._clean_str_dict(by_algo)
            if cleaned:
                parsed[arch] = cleaned
        return parsed

    def parse(self, response_data: str) -> ParsedPackage | None:
        """解析 metadata API 响应为 ``ParsedPackage``；结构不符返回 None。"""
        data = self._parse_response(response_data)
        if data is None:
            return None

        version = data.get("version")
        if not isinstance(version, str) or not version:
            logger.warning("API 响应缺少有效的 data.version 字段")
            return None

        urls = self._clean_str_dict(data.get("urls"))
        if not urls:
            logger.warning("API 响应 data.urls 中无有效架构 URL")
            return None

        download_urls_raw = data.get("download_urls")
        if not isinstance(download_urls_raw, dict):
            logger.warning("API 响应缺少 data.download_urls 字段")
            return None
        download_urls = self._clean_str_dict(download_urls_raw)

        return ParsedPackage(
            version=version,
            urls=urls,
            download_urls=download_urls,
            hashes=self._parse_hashes(data.get("hashes")),
            hashes_expected=data.get("hashes_expected") is True,
        )

    @staticmethod
    def _parse_response(response_data: str) -> dict[str, Any] | None:
        """解析 JSON 响应并返回 ``data`` 段；结构不符返回 None。"""
        if not isinstance(response_data, str):
            return None
        try:
            data: Any = json.loads(response_data)
        except json.JSONDecodeError:
            logger.warning("API 响应 JSON 解析失败: %.200s...", response_data)
            return None
        if not isinstance(data, dict):
            return None
        if data.get("code") != 0:
            logger.warning("API 返回非 0 code: %r", data.get("code"))
            return None
        inner: Any = data.get("data")
        if not isinstance(inner, dict):
            logger.warning("API 响应缺少 data 段")
            return None
        return inner
