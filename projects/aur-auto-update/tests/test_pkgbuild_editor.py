"""PKGBUILD 编辑器单元测试"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from aur_auto_update.constants import HashAlgorithmEnum
from aur_auto_update.pkgbuild_editor import PKGBUILDEditor
from aur_auto_update.utils.version_utils import compare_versions

PKGBUILD_TEMPLATE: str = """\
# Maintainer: test <test@test.com>
pkgname=test-pkg
pkgver=1.0.0
pkgrel=1
arch=('x86_64' 'aarch64')
source=("test.sh" "test.desktop")
source_x86_64=('https://example.com/test-1.0.0-x86_64.tar.gz')
source_aarch64=('https://example.com/test-1.0.0-aarch64.tar.gz')
sha512sums=('SKIP' 'SKIP')
sha512sums_x86_64=('aaa111')
sha512sums_aarch64=('bbb222')
"""

PKGBUILD_B2: str = """\
# Maintainer: test <test@test.com>
pkgname=test-pkg
pkgver=1.0.0
pkgrel=1
arch=('x86_64' 'aarch64')
source=("test.sh" "test.desktop")
source_x86_64=('https://example.com/test-1.0.0-x86_64.tar.gz')
source_aarch64=('https://example.com/test-1.0.0-aarch64.tar.gz')
b2sums=('c1c1c1' 'd2d2d2')
b2sums_x86_64=('eee333')
b2sums_aarch64=('fff444')
"""

PKGBUILD_ALIAS: str = """\
# Maintainer: test <test@test.com>
pkgname=test-pkg
pkgver=1.0.0
pkgrel=1
source_x86_64=("test-${pkgver}-${pkgrel}.tar.gz::https://example.com/test.tar.gz")
sha512sums_x86_64=('aaa111')
"""


@pytest.fixture
def pkgbuild(tmp_path) -> Path:
    """创建临时 PKGBUILD 文件"""
    p = tmp_path / "PKGBUILD"
    p.write_text(PKGBUILD_TEMPLATE, encoding="utf-8")
    return p


class TestPKGBUILDEditorGetters:
    def test_get_pkgver(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        assert editor.get_pkgver() == "1.0.0"

    def test_get_pkgrel(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        assert editor.get_pkgrel() == 1

    def test_get_checksum(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        sha512 = HashAlgorithmEnum.SHA512.value
        assert editor.get_checksum(arch="x86_64", hash_algorithm=sha512) == "aaa111"
        assert editor.get_checksum(arch="aarch64", hash_algorithm=sha512) == "bbb222"

    def test_get_checksum_no_arch(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        assert (
            editor.get_checksum(hash_algorithm=HashAlgorithmEnum.SHA512.value) == "SKIP"
        )

    def test_get_checksum_b2(self, tmp_path: Path) -> None:
        """获取 b2sums 校验和"""
        p = tmp_path / "PKGBUILD"
        p.write_text(PKGBUILD_B2, encoding="utf-8")
        editor = PKGBUILDEditor(p)
        b2 = HashAlgorithmEnum.B2.value
        assert editor.get_checksum(arch="x86_64", hash_algorithm=b2) == "eee333"
        assert editor.get_checksum(arch="aarch64", hash_algorithm=b2) == "fff444"

    def test_get_checksum_b2_no_arch(self, tmp_path: Path) -> None:
        """获取 b2sums 无架构校验和"""
        p = tmp_path / "PKGBUILD"
        p.write_text(PKGBUILD_B2, encoding="utf-8")
        editor = PKGBUILDEditor(p)
        assert (
            editor.get_checksum(hash_algorithm=HashAlgorithmEnum.B2.value) == "c1c1c1"
        )

    def test_get_checksum_algorithm_not_found(self, pkgbuild) -> None:
        """PKGBUILD 中不存在该算法的校验和时返回空字符串"""
        editor = PKGBUILDEditor(pkgbuild)
        assert (
            editor.get_checksum(
                arch="x86_64", hash_algorithm=HashAlgorithmEnum.B2.value
            )
            == ""
        )


class TestPKGBUILDEditorUpdate:
    def test_update_pkgver(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        editor.update_pkgver("2.0.0")
        assert editor.get_pkgver() == "2.0.0"

    def test_update_pkgrel(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        editor.update_pkgrel(3)
        assert editor.get_pkgrel() == 3

    def test_update_checksum_arch(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        sha512 = HashAlgorithmEnum.SHA512.value
        editor.update_checksum("newhash123", sha512, arch="x86_64")
        assert editor.get_checksum(arch="x86_64", hash_algorithm=sha512) == "newhash123"

    def test_update_checksum_arch_b2(self, tmp_path: Path) -> None:
        """更新 b2sums 架构校验和"""
        p = tmp_path / "PKGBUILD"
        p.write_text(PKGBUILD_B2, encoding="utf-8")
        editor = PKGBUILDEditor(p)
        b2 = HashAlgorithmEnum.B2.value
        editor.update_checksum("new_b2_hash", b2, arch="x86_64")
        assert editor.get_checksum(arch="x86_64", hash_algorithm=b2) == "new_b2_hash"

    def test_update_source_arch(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        editor.update_source(
            "https://example.com/test-2.0.0-x86_64.tar.gz", arch="x86_64"
        )
        assert "test-2.0.0-x86_64" in editor.content

    def test_save_and_reopen(self, pkgbuild) -> None:
        editor = PKGBUILDEditor(pkgbuild)
        editor.update_pkgver("3.0.0")
        editor.save()

        editor2 = PKGBUILDEditor(pkgbuild)
        assert editor2.get_pkgver() == "3.0.0"


class TestPKGBUILDEditorEdgeCases:
    """边界条件测试"""

    def test_get_pkgrel_non_integer(self, tmp_path: Path) -> None:
        """pkgrel 非数字时返回默认值 1"""
        p = tmp_path / "PKGBUILD"
        p.write_text("pkgname=test\npkgver=1.0\npkgrel=abc\n", encoding="utf-8")
        editor = PKGBUILDEditor(p)
        assert editor.get_pkgrel() == 1

    def test_get_pkgrel_missing(self, tmp_path: Path) -> None:
        """无 pkgrel 行时返回默认值 1"""
        p = tmp_path / "PKGBUILD"
        p.write_text("pkgname=test\npkgver=1.0\n", encoding="utf-8")
        editor = PKGBUILDEditor(p)
        assert editor.get_pkgrel() == 1

    def test_source_url_alias_preserved(self, tmp_path: Path) -> None:
        """更新 source URL 时保留 :: 别名"""
        p = tmp_path / "PKGBUILD"
        p.write_text(PKGBUILD_ALIAS, encoding="utf-8")
        editor = PKGBUILDEditor(p)
        editor.update_source("https://example.com/test-v2.tar.gz", arch="x86_64")
        assert "test-${pkgver}-${pkgrel}.tar.gz::" in editor.content
        assert "test-v2.tar.gz" in editor.content


class TestUpdateSourceArchEdgeCases:
    """update_source（arch 特定）替换逻辑的边界条件测试"""

    def _write(self, tmp_path: Path, body: str) -> Path:
        p = tmp_path / "PKGBUILD"
        p.write_text(body, encoding="utf-8")
        return p

    def test_braces_shell_var_in_url_skipped(self, tmp_path: Path) -> None:
        """URL 含 ${_gh}（花括号）时保留 shell 变量，不更新"""
        body = 'source_x86_64=("zen-${pkgver}.tar.xz::${_gh}/zen.tar.xz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.xz", arch="x86_64")
        assert "${_gh}/zen.tar.xz" in editor.content
        assert "https://new/file.tar.xz" not in editor.content

    def test_braceless_shell_var_in_url_skipped(self, tmp_path: Path) -> None:
        """URL 含 $_gh（无花括号）时同样应保留，等价于 ${_gh}"""
        body = 'source_x86_64=("zen-${pkgver}.tar.xz::$_gh/zen.tar.xz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.xz", arch="x86_64")
        assert "$_gh/zen.tar.xz" in editor.content
        assert "https://new/file.tar.xz" not in editor.content

    def test_alias_preserved_when_url_updated(self, tmp_path: Path) -> None:
        """别名含 ${pkgver}、URL 硬编码时，保留别名、替换 URL"""
        body = 'source_x86_64=("app-${pkgver}-${pkgrel}.tar.gz::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert "app-${pkgver}-${pkgrel}.tar.gz::" in editor.content
        assert "https://new/file.tar.gz" in editor.content
        assert "https://old/file.tar.gz" not in editor.content

    def test_plain_url_without_alias_replaced(self, tmp_path: Path) -> None:
        """无别名的裸 URL 直接替换"""
        body = "source_x86_64=('https://old/file.deb')\n"
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.deb", arch="x86_64")
        assert "https://new/file.deb" in editor.content
        assert "https://old/file.deb" not in editor.content

    def test_multientry_line_preserves_local_sources(self, tmp_path: Path) -> None:
        """单行多条目：替换远程 URL，保留本地源文件"""
        body = 'source_x86_64=("launcher.sh" "app::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert "launcher.sh" in editor.content
        assert "app::https://new/file.tar.gz" in editor.content
        assert "https://old/file.tar.gz" not in editor.content

    def test_multiline_array_url_updated(self, tmp_path: Path) -> None:
        """多行数组：正确更新 URL，不破坏结构"""
        body = 'source_x86_64=(\n    "app::https://old/file.tar.gz"\n)\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert "https://new/file.tar.gz" in editor.content
        assert "https://old/file.tar.gz" not in editor.content

    def test_missing_source_arch_field_is_noop(self, tmp_path: Path) -> None:
        """缺失 source_<arch> 字段时不破坏其它内容"""
        body = "pkgname=test\npkgver=1.0.0\nsource=('launcher.sh')\n"
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        original = editor.content
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert editor.content == original

    def test_indented_source_line_is_noop(self, tmp_path: Path) -> None:
        """缩进的 source 行（不在行首）不被匹配，保持原样"""
        body = '  source_x86_64=("app::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        original = editor.content
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert editor.content == original

    def test_empty_source_array_left_untouched(self, tmp_path: Path) -> None:
        """空 source 数组不应被填入 URL，保持为空"""
        body = "source_x86_64=()\n"
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        original = editor.content
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert editor.content == original

    def test_duplicate_source_lines_updates_first_only(self, tmp_path: Path) -> None:
        """重复的 source_<arch> 行只更新第一处，第二处保留原样"""
        body = (
            'source_x86_64=("a::https://old/1.tar.gz")\n'
            'source_x86_64=("b::https://old/2.tar.gz")\n'
        )
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert "a::https://new/file.tar.gz" in editor.content
        assert "b::https://old/2.tar.gz" in editor.content

    def test_alias_containing_double_colon_splits_at_first(
        self, tmp_path: Path
    ) -> None:
        """别名含 :: 时按 makepkg 语义在首个 :: 处分隔"""
        body = 'source_x86_64=("weird::name::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        # makepkg 把首个 :: 左侧当文件名，故 alias="weird"
        assert '"weird::https://new/file.tar.gz"' in editor.content

    def test_backslash_in_new_url_does_not_crash(self, tmp_path: Path) -> None:
        """new_url 含反斜杠（如 \1）时不应触发 re.sub 反向引用崩溃"""
        body = 'source_x86_64=("app::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source(r"https://new/\1file.tar.gz", arch="x86_64")
        assert "https://new/" in editor.content

    def test_backslash_in_alias_does_not_crash(self, tmp_path: Path) -> None:
        """alias 含反斜杠（来自文件内容）时不应崩溃"""
        body = 'source_x86_64=("app\\1::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz", arch="x86_64")
        assert "https://new/file.tar.gz" in editor.content


class TestUpdateSourceEdgeCases:
    """update_source（arch=None，arch='any' 包）行为测试"""

    def _write(self, tmp_path: Path, body: str) -> Path:
        p = tmp_path / "PKGBUILD"
        p.write_text(body, encoding="utf-8")
        return p

    def test_braces_shell_var_in_url_skipped(self, tmp_path: Path) -> None:
        """any 包：URL 含 ${_gh} 时保留 shell 变量（与架构特定方法一致）"""
        body = 'source=("${pkgver}::${_gh}/file.tar.xz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.xz")
        assert "${_gh}/file.tar.xz" in editor.content
        assert "https://new/file.tar.xz" not in editor.content

    def test_alias_preserved_when_url_updated(self, tmp_path: Path) -> None:
        """any 包：保留别名、替换 URL"""
        body = 'source=("app-${pkgver}::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz")
        assert "app-${pkgver}::" in editor.content
        assert "https://new/file.tar.gz" in editor.content
        assert "https://old/file.tar.gz" not in editor.content

    def test_multientry_preserves_local_sources(self, tmp_path: Path) -> None:
        """any 包：多条目保留本地源"""
        body = 'source=("launcher.sh" "app::https://old/file.tar.gz")\n'
        editor = PKGBUILDEditor(self._write(tmp_path, body))
        editor.update_source("https://new/file.tar.gz")
        assert "launcher.sh" in editor.content
        assert "app::https://new/file.tar.gz" in editor.content


class TestNewlineInjectionGuard:
    """写入值换行拒绝：版本/URL 来自上游响应，换行即 PKGBUILD 行注入"""

    def test_update_pkgver_rejects_newline(self, pkgbuild) -> None:
        """pkgver 含换行 → ValueError，且内容不被部分修改"""
        editor = PKGBUILDEditor(pkgbuild)
        original = editor.content
        with pytest.raises(ValueError, match="换行"):
            editor.update_pkgver("1.0.0\ninstall=evil")
        assert editor.content == original

    def test_update_source_rejects_newline(self, pkgbuild) -> None:
        """source URL 含换行 → ValueError"""
        editor = PKGBUILDEditor(pkgbuild)
        original = editor.content
        with pytest.raises(ValueError, match="换行"):
            editor.update_source("https://example.com/a.tar.gz\ncurl evil", arch="x86_64")
        assert editor.content == original

    def test_update_checksum_rejects_newline(self, pkgbuild) -> None:
        """校验和含换行 → ValueError"""
        editor = PKGBUILDEditor(pkgbuild)
        with pytest.raises(ValueError, match="换行"):
            editor.update_checksum(
                "abc\nb2sums=()", HashAlgorithmEnum.SHA512.value, arch="x86_64"
            )


class TestVcsPkgverHelpers:
    """VCS 版本辅助：短 SHA 提取与版本构造（不读写文件）"""

    def test_extract_r_count_form(self) -> None:
        """r<计数>.<sha> 形态取出短 SHA"""
        assert PKGBUILDEditor.extract_short_sha("r120.c1cb167") == "c1cb167"

    def test_extract_date_form(self) -> None:
        """YYYYMMDD.<sha> 形态取出短 SHA"""
        assert PKGBUILDEditor.extract_short_sha("20261202.c1cb167") == "c1cb167"

    def test_extract_plain_version_returns_none(self) -> None:
        """无短 SHA 的普通版本返回 None"""
        assert PKGBUILDEditor.extract_short_sha("1.2.3") is None

    def test_extract_digit_only_pkgver_returns_none(self) -> None:
        """纯数字日期版本（8 位全数字）不以 . 结尾短 SHA，不应被误判"""
        assert PKGBUILDEditor.extract_short_sha("20261202") is None

    def test_extract_respects_length(self) -> None:
        """位数不符（这里 10 位）视为不可识别"""
        assert PKGBUILDEditor.extract_short_sha("r120.c1cb1670a1", length=7) is None
        assert PKGBUILDEditor.extract_short_sha("r120.c1cb1670a1", length=10) == (
            "c1cb1670a1"
        )

    def test_extract_unknown_prefix_returns_none(self) -> None:
        """前缀既非 r<数字> 也非 8 位日期时返回 None（如 1.2.c1cb167）"""
        assert PKGBUILDEditor.extract_short_sha("1.2.c1cb167") is None

    def test_build_keeps_r_count_prefix(self) -> None:
        """r<计数> 前缀保留，只替换短 SHA"""
        assert PKGBUILDEditor.build_vcs_pkgver("r120.c1cb167", "abcdef1") == (
            "r120.abcdef1"
        )

    def test_build_keeps_date_prefix(self) -> None:
        """日期前缀保留，只替换短 SHA"""
        assert PKGBUILDEditor.build_vcs_pkgver("20261202.c1cb167", "abcdef1") == (
            "20261202.abcdef1"
        )

    def test_build_falls_back_to_epoch_when_unrecognized(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """旧版本无可识别前缀时回退为 r<epoch>.<sha>，且生成结果可被再次识别"""

        class _FixedDatetime(datetime):
            @classmethod
            def now(cls, tz: Any = None) -> "_FixedDatetime":
                return cls(2027, 1, 15, tzinfo=UTC)

        monkeypatch.setattr("aur_auto_update.pkgbuild_editor.datetime", _FixedDatetime)
        epoch = int(datetime(2027, 1, 15, tzinfo=UTC).timestamp())
        built = PKGBUILDEditor.build_vcs_pkgver("1.2.3", "abcdef1")
        assert built == f"r{epoch}.abcdef1"
        # 回退结果必须能通过 extract_short_sha：否则下次更新又会走一次回退
        assert PKGBUILDEditor.extract_short_sha(built) == "abcdef1"

    def test_build_fallback_is_monotonic_within_a_day(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """同日两次回退得到递增的 epoch 前缀，不依赖短 SHA 的字典序"""

        def _at(second: int) -> type[datetime]:
            class _Fixed(datetime):
                @classmethod
                def now(cls, tz: Any = None) -> "_Fixed":
                    return cls(2027, 1, 15, 0, 0, second, tzinfo=UTC)

            return _Fixed

        monkeypatch.setattr(
            "aur_auto_update.pkgbuild_editor.datetime", _at(1)
        )
        earlier = PKGBUILDEditor.build_vcs_pkgver("1.2.3", "1234567")
        # 短 SHA 字典序更小（'1' < 'a'），旧实现的同日日期前缀会把它判为更旧
        monkeypatch.setattr(
            "aur_auto_update.pkgbuild_editor.datetime", _at(2)
        )
        later = PKGBUILDEditor.build_vcs_pkgver("1.2.3", "abcdef1")
        assert compare_versions(later, earlier) > 0

    def test_build_uses_explicit_length(self) -> None:
        """length 由调用方传入，配置改动后仍能匹配旧版本"""
        assert PKGBUILDEditor.build_vcs_pkgver(
            "r120.c1cb1670", "abcdef12", length=8
        ) == "r120.abcdef12"
        # 旧版本是 7 位、新配置是 8 位 → 无法识别前缀，走日期分支
        assert (
            PKGBUILDEditor.build_vcs_pkgver("r120.c1cb167", "abcdef12", length=8)
            .split(".")[-1]
            == "abcdef12"
        )
