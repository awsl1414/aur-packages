"""PKGBUILD 文件编辑器模块"""

import re
from datetime import UTC, datetime
from pathlib import Path

from aur_auto_update.constants import HashAlgorithmEnum

# shell 变量引用：匹配 ${VAR} 或 $VAR / $_VAR（无花括号形式）
_SHELL_VAR_RE = re.compile(r"\$\{|\$[A-Za-z_]")
# 远程 URL 协议头，如 https://、git+https://
_REMOTE_PROTO_RE = re.compile(r"^[a-z][a-z0-9+.\-]*://", re.IGNORECASE)
# source 数组内的引号条目（双引号或单引号）
_SOURCE_ENTRY_RE = re.compile(r'"([^"]*)"|\'([^\']*)\'')
# 顶层标量字符串变量赋值，如 _ghurl="https://..." 或 _pkgname='foo'
_TOP_VAR_RE = re.compile(
    r'^([A-Za-z_][A-Za-z0-9_]*)=(?:"([^"\r\n]*)"|\'([^\'\r\n]*)\'|([^\s\r\n#()]+))\s*$',
    re.MULTILINE,
)
# 变量展开：${VAR} 或 $VAR
_VAR_EXPAND_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
# 换行/回车：写入值携带即可向 PKGBUILD 注入任意新行
_NEWLINE_RE = re.compile(r"[\r\n]")


class PKGBUILDEditor:
    """PKGBUILD 文件编辑器：加载内容到内存，编辑后经 ``save()`` 显式写盘"""

    def __init__(self, pkgbuild_path: Path) -> None:
        self.pkgbuild_path = pkgbuild_path
        self.content = ""
        self._load_content()

    def _load_content(self) -> None:
        """加载 PKGBUILD 文件内容"""
        with open(self.pkgbuild_path, "r", encoding="utf-8") as f:
            self.content = f.read()

    def _save_content(self) -> None:
        """保存 PKGBUILD 文件内容"""
        with open(self.pkgbuild_path, "w", encoding="utf-8") as f:
            f.write(self.content)

    def _update_scalar_field(self, field: str, value: str) -> None:
        """替换 ^field=.*$ 整行为 field=value（MULTILINE）。字段不存在时无操作。

        - 用 lambda 返回替换文本，避免 value 中的反斜杠被当作反向引用（与
          _update_source_field 的安全姿态一致）；
        - 拒绝含换行的写入值（版本/校验和来自上游响应，换行即 PKGBUILD 行注入）。
        """
        if _NEWLINE_RE.search(value):
            raise ValueError(f"字段 {field} 的写入值含换行符，已拒绝: {value!r}")
        self.content = re.sub(
            rf"^{re.escape(field)}=.*$",
            lambda _m: f"{field}={value}",
            self.content,
            flags=re.MULTILINE,
        )

    def _get_scalar_field(self, field: str) -> str | None:
        """返回 ^field=(.*)$ 的捕获值；字段不存在返回 None。"""
        match = re.search(
            rf"^{re.escape(field)}=(.*)$", self.content, flags=re.MULTILINE
        )
        return match.group(1) if match else None

    def _get_scalar_field_as_int(self, field: str, default: int | None) -> int | None:
        """取标量并按 int 解析；缺失或解析失败返回 default。"""
        raw = self._get_scalar_field(field)
        if raw is None:
            return default
        try:
            return int(raw)
        except ValueError:
            return default

    def update_pkgver(self, new_version: str) -> None:
        """更新 pkgver 字段"""
        self._update_scalar_field("pkgver", new_version)

    def update_pkgrel(self, new_pkgrel: int = 1) -> None:
        """更新 pkgrel 字段"""
        self._update_scalar_field("pkgrel", str(new_pkgrel))

    def update_source(self, new_url: str, *, arch: str | None = None) -> None:
        """更新 source URL，保留别名与本地源条目；URL 含 shell 变量时跳过。

        arch=None 更新非架构特定 source=()（arch=('any') 包），否则更新 source_<arch>=()。
        """
        field = "source" if arch is None else f"source_{arch}"
        self._update_source_field(re.escape(field), new_url)

    @staticmethod
    def _has_shell_var(text: str) -> bool:
        """文本是否包含 shell 变量引用（${VAR} 或 $VAR/$_VAR）"""
        return _SHELL_VAR_RE.search(text) is not None

    @staticmethod
    def _is_remote_entry(value: str) -> bool:
        """source 条目是否为远程 URL（带 :: 别名或以协议头开头）"""
        return "::" in value or bool(_REMOTE_PROTO_RE.match(value))

    def _update_source_field(self, field_pattern: str, new_url: str) -> None:
        """更新 source / source_<arch> 字段的远程 URL。

        - 支持单行/多行、单条目/多条目数组；本地源条目（如 launcher.sh）原样保留。
        - 仅替换第一个远程条目；其 URL 部分含 shell 变量引用时整段保留。
        - 别名中的 shell 变量（如 ${pkgver}，用于文件名缓存破除）始终保留。
        - re.sub 用函数返回替换文本，避免 new_url/alias 中的反斜杠被当作反向引用。
        - 拒绝含换行的写入值（与 _update_scalar_field 同一注入面）。
        """
        if _NEWLINE_RE.search(new_url):
            raise ValueError(f"source 写入值含换行符，已拒绝: {new_url!r}")
        block_re = re.compile(
            rf"^({field_pattern})=\((.*?)\)\s*$",
            re.MULTILINE | re.DOTALL,
        )
        match = block_re.search(self.content)
        if not match:
            return  # 字段缺失，保持原样

        field = match.group(1)
        inner = match.group(2)
        entries = [
            em.group(1) if em.group(1) is not None else em.group(2)
            for em in _SOURCE_ENTRY_RE.finditer(inner)
        ]
        if not entries:
            return  # 空数组，保持原样

        remote_idx = next(
            (i for i, entry in enumerate(entries) if self._is_remote_entry(entry)),
            None,
        )
        if remote_idx is None:
            return  # 无远程条目，保持原样

        target = entries[remote_idx]
        if "::" in target:
            # 首个 :: 分隔别名与 URL，与 makepkg 语义一致
            alias, _, url = target.partition("::")
            if self._has_shell_var(url):
                return  # URL 含 shell 变量引用，保留模板
            entries[remote_idx] = f"{alias}::{new_url}"
        else:
            if self._has_shell_var(target):
                return
            entries[remote_idx] = new_url

        new_inner = " ".join(f'"{entry}"' for entry in entries)
        new_block = f"{field}=({new_inner})"
        # count=1：仅更新第一个匹配块；lambda 返回值不被解析为反向引用模板
        self.content = block_re.sub(lambda _m: new_block, self.content, count=1)

    @staticmethod
    def _array_block_pattern(field: str) -> re.Pattern[str]:
        return re.compile(rf"^({re.escape(field)})=\((.*?)\)\s*$", re.MULTILINE | re.DOTALL)

    def _get_array_entries(self, field: str) -> list[str]:
        match = self._array_block_pattern(field).search(self.content)
        if not match:
            return []
        return [
            em.group(1) if em.group(1) is not None else em.group(2)
            for em in _SOURCE_ENTRY_RE.finditer(match.group(2))
        ]

    def _get_top_level_vars(self) -> dict[str, str]:
        result: dict[str, str] = {}
        for match in _TOP_VAR_RE.finditer(self.content):
            value = (
                match.group(2)
                if match.group(2) is not None
                else match.group(3)
                if match.group(3) is not None
                else match.group(4)
            )
            result[match.group(1)] = value
        return result

    def _expand_vars(self, text: str, variables: dict[str, str]) -> str:
        """按有限轮次展开 PKGBUILD 变量引用（如 ${_ghurl} / ${pkgver}）。"""
        current = text
        for _ in range(5):
            expanded = _VAR_EXPAND_RE.sub(
                lambda m: variables.get(m.group(1) or m.group(2), m.group(0)),
                current,
            )
            if expanded == current:
                break
            current = expanded
        return current

    def get_source_entries(self, *, arch: str | None = None) -> list[str]:
        """读取 source / source_<arch> 数组内的全部条目（含本地与远程）。"""
        field = "source" if arch is None else f"source_{arch}"
        return self._get_array_entries(field)

    def get_remote_source_urls(
        self,
        *,
        arch: str | None = None,
        pkgver: str | None = None,
        pkgrel: int | None = None,
    ) -> list[tuple[int, str]]:
        """返回远程源条目的 ``(数组下标, 展开后的下载 URL)`` 列表。

        展开 PKGBUILD 顶层标量变量及 ``pkgver`` / ``pkgrel`` / ``CARCH``。
        仅在展开后仍残留 ``$`` 变量引用时抛 ``ValueError``，避免用残缺 URL 下载。
        """
        entries = self.get_source_entries(arch=arch)
        variables = self._get_top_level_vars()
        if pkgver is not None:
            variables["pkgver"] = pkgver
        if pkgrel is not None:
            variables["pkgrel"] = str(pkgrel)
        if arch is not None:
            variables["CARCH"] = arch

        remotes: list[tuple[int, str]] = []
        for idx, entry in enumerate(entries):
            raw_url = entry.partition("::")[2] if "::" in entry else entry
            url = self._expand_vars(raw_url, variables)
            # 先展开变量再判远程协议头，否则 "${_ghurl}/..." 会被误判为本地文件
            if not ("::" in entry or _REMOTE_PROTO_RE.match(url)):
                # 含未解析变量的条目可能是远程模板，显式报错而非静默当成本地文件
                if self._has_shell_var(url):
                    raise ValueError(
                        f"source URL 含未解析的变量引用: {raw_url!r} -> {url!r}"
                    )
                continue
            if self._has_shell_var(url):
                raise ValueError(f"source URL 含未解析的变量引用: {raw_url!r} -> {url!r}")
            remotes.append((idx, url))
        return remotes

    def update_checksums(
        self,
        new_checksums: list[str],
        hash_algorithm: str,
        *,
        arch: str | None = None,
    ) -> None:
        """替换整个 ``<algo>sums`` / ``<algo>sums_<arch>`` 数组（兼容单行与多行）。"""
        for checksum in new_checksums:
            if _NEWLINE_RE.search(checksum):
                raise ValueError(f"校验和写入值含换行符，已拒绝: {checksum!r}")
        field = (
            f"{hash_algorithm}sums_{arch}"
            if arch is not None
            else f"{hash_algorithm}sums"
        )
        if len(new_checksums) <= 1:
            joined = f"'{new_checksums[0]}'" if new_checksums else ""
            new_block = f"{field}=({joined})"
        else:
            lines = "\n".join(f"    '{c}'" for c in new_checksums)
            new_block = f"{field}=(\n{lines}\n)"
        block_re = self._array_block_pattern(field)
        self.content = block_re.sub(lambda _m: new_block, self.content, count=1)

    def update_checksum(
        self, new_checksum: str, hash_algorithm: str, *, arch: str | None = None
    ) -> None:
        """更新单条校验和字段（兼容单行与多行块）。

        arch=None 更新非架构特定 sums=()（arch=('any') 包），否则更新 sums_<arch>=()。
        """
        self.update_checksums([new_checksum], hash_algorithm, arch=arch)

    def get_pkgver(self) -> str:
        """获取当前 pkgver 值"""
        return self._get_scalar_field("pkgver") or ""

    def get_pkgrel(self) -> int:
        """获取当前 pkgrel 值"""
        value = self._get_scalar_field_as_int("pkgrel", 1)
        return value if value is not None else 1

    @staticmethod
    def _vcs_pkgver_pattern(length: int) -> re.Pattern[str]:
        """VCS pkgver 的结构：``r<计数>`` 或 8 位日期，后接 ``.`` 与定长短 SHA。

        只认这两种前缀：否则 ``pkgver=20261202`` 这类纯数字版本会被当成短 SHA。
        """
        return re.compile(rf"(?P<prefix>r\d+|\d{{8}})\.(?P<sha>[0-9a-f]{{{length}}})")

    @classmethod
    def extract_short_sha(cls, pkgver: str, length: int = 7) -> str | None:
        """从 ``pkgver`` 取出 ``length`` 位短 SHA，不符合 VCS 版本结构时返回 None。"""
        match = cls._vcs_pkgver_pattern(length).fullmatch(pkgver)
        return match.group("sha") if match else None

    @classmethod
    def build_vcs_pkgver(
        cls, current_pkgver: str, new_short_sha: str, length: int = 7
    ) -> str:
        """构造 VCS 包的新 pkgver：保留旧版本前缀，只替换短 SHA。

        ``length`` 须与 ``extract_short_sha`` 一致（即配置的 short_sha_length）。
        旧版本不符合 VCS 版本结构时回退为 ``r<epoch-second>.<sha>``，仍满足
        ``r\\d+`` 前缀结构，下次可被 ``extract_short_sha`` 识别。

        回退分支不能用日期（``YYYYMMDD``）作前缀：同一天内远端出现两次新提交时
        前缀相同，比较落到短 SHA 段；``compare_versions`` 对非数字段按字符串比较，
        ``1234567`` 会排在 ``abcdef1`` 之前，新版本被判为更旧、AUR 侧出现降级。
        epoch 秒随时间单调递增，与短 SHA 的字典序无关。
        """
        match = cls._vcs_pkgver_pattern(length).fullmatch(current_pkgver)
        if match is not None:
            return f"{match.group('prefix')}.{new_short_sha}"
        return f"r{int(datetime.now(UTC).timestamp())}.{new_short_sha}"

    def get_checksums(
        self, *, arch: str | None = None, hash_algorithm: str = HashAlgorithmEnum.B2.value
    ) -> list[str]:
        """读取 ``<algo>sums`` / ``<algo>sums_<arch>`` 数组内的全部校验和（兼容多行）。"""
        field = (
            f"{hash_algorithm}sums_{arch}"
            if arch is not None
            else f"{hash_algorithm}sums"
        )
        return self._get_array_entries(field)

    def get_checksum(
        self, *, arch: str | None = None, hash_algorithm: str = HashAlgorithmEnum.B2.value
    ) -> str:
        """获取当前首条校验和值。

        arch=None 读取非架构特定 sums=()（arch=('any') 包），否则读取 sums_<arch>=()。
        默认 b2 与全局配置默认一致，便于单独排查时少传一个参数。
        """
        values = self.get_checksums(arch=arch, hash_algorithm=hash_algorithm)
        return values[0] if values else ""

    def save(self) -> None:
        """保存所有更改到文件"""
        self._save_content()
