"""electron_inspector 的判定逻辑测试。

被测逻辑全部基于文件事实（ELF 头、原生模块符号、PKGBUILD 变量），因此用临时
目录构造最小样本，不依赖真实上游包。
"""

from pathlib import Path

import pytest

from aur_auto_update.electron_inspector import (
    Decision,
    NativeModuleKind,
    decide,
    detect_arch,
    official_electron_available,
    probe_electron,
    resolve_root,
)

# e_machine 位于 ELF 头偏移 18 处（16 字节 e_ident + 2 字节 e_type）
_ELF_X86_64 = b"\x7fELF" + b"\x00" * 14 + (0x3E).to_bytes(2, "little") + b"\x00" * 40
_ELF_AARCH64 = b"\x7fELF" + b"\x00" * 14 + (0xB7).to_bytes(2, "little") + b"\x00" * 40


def _write_app(root: Path, *, elf: bytes = _ELF_X86_64, strings: bytes = b"") -> Path:
    """构造一个最小的 Electron 分发目录，返回主二进制路径。"""
    app_dir = root / "opt" / "App"
    app_dir.mkdir(parents=True, exist_ok=True)
    # 真实分发在应用根目录总带 resources.pak，resolve_root 据此识别已解包产物
    (app_dir / "resources.pak").write_bytes(b"pak")
    binary = app_dir / "app-binary"
    binary.write_bytes(elf + strings + b"\x00" * 1024)
    return binary


def _write_node_module(path: Path, *, napi: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x7fELF" + (b"napi_register_module_v1" if napi else b"node_module_register"))


def _write_pkgbuild(directory: Path, major: int | None) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    pkgbuild = directory / "PKGBUILD"
    body = "pkgname=test-bin\n"
    if major is not None:
        body += f"_electronversion={major}\n"
    pkgbuild.write_text(body, encoding="utf-8")
    return pkgbuild


def _fake_pacman(
    directory: Path, *, exit_code: int, stdout: str, record: bool = False
) -> Path:
    """生成一个假的 pacman，用于验证调用参数与退出码处理。"""
    script = directory / "pacman"
    lines = ["#!/bin/sh"]
    if record:
        lines.append(f'printf "%s" "$*" > "{directory / "args.txt"}"')
    lines.append(f'printf "%s" "{stdout}"')
    lines.append(f"exit {exit_code}")
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")
    script.chmod(0o755)
    return script


class TestVersionDetection:
    def test_reads_electron_version_from_binary(self, tmp_path: Path) -> None:
        """主二进制里的 Electron/<ver> 是最终依据"""
        _write_app(tmp_path, strings=b"Electron/41.0.3")
        probe = probe_electron(tmp_path)
        assert probe.version == "41.0.3"
        assert probe.major == 41

    def test_pkgbuild_variable_takes_precedence(self, tmp_path: Path) -> None:
        """PKGBUILD 的 _electronversion 优先，免于扫描数百 MB 二进制"""
        _write_app(tmp_path, strings=b"Electron/41.0.3")
        pkgbuild = _write_pkgbuild(tmp_path, 45)
        probe = probe_electron(tmp_path, pkgbuild=pkgbuild)
        assert probe.version == "45"
        assert probe.major == 45

    def test_version_file_used_before_binary(self, tmp_path: Path) -> None:
        """纯文本 version 文件优先于二进制字符串"""
        _write_app(tmp_path, strings=b"Electron/41.0.3")
        (tmp_path / "electron").mkdir()
        (tmp_path / "electron" / "version").write_text("36.6.0\n", encoding="utf-8")
        assert probe_electron(tmp_path).version == "36.6.0"

    def test_missing_version_yields_none(self, tmp_path: Path) -> None:
        """无版本证据时不猜测"""
        _write_app(tmp_path)
        assert probe_electron(tmp_path).version is None

    def test_version_spanning_chunk_boundary_detected(self, tmp_path: Path) -> None:
        """版本串跨越分块边界时不能漏检（分块间必须保留重叠）"""
        binary = tmp_path / "app"
        # 主二进制按 ELF 头识别；字符串起点落在第二个 8 MiB 块的前几个字节
        binary.write_bytes(b"\x7fELF" + b"A" * ((8 << 20) - 10) + b"Electron/41.2.3" + b"B" * 64)
        assert probe_electron(tmp_path).version == "41.2.3"


class TestNativeModules:
    def test_classifies_napi_and_legacy(self, tmp_path: Path) -> None:
        _write_node_module(tmp_path / "a" / "napi.node", napi=True)
        _write_node_module(tmp_path / "b" / "legacy.node", napi=False)
        probe = probe_electron(tmp_path)
        kinds = {m.path.name: m.kind for m in probe.native_modules}
        assert kinds["napi.node"] is NativeModuleKind.NAPI
        assert kinds["legacy.node"] is NativeModuleKind.LEGACY
        assert [m.path.name for m in probe.legacy_modules] == ["legacy.node"]

    def test_module_without_registration_symbols_is_ignored(self, tmp_path: Path) -> None:
        """既无 N-API 也无传统注册符号的 .node 不具备 ABI 约束，不计入"""
        path = tmp_path / "plugin.node"
        path.write_bytes(b"\x7fELF" + b"nothing useful here")
        assert probe_electron(tmp_path).native_modules == ()


class TestSelfUpdateAndRunAsNode:
    def test_detects_electron_updater(self, tmp_path: Path) -> None:
        (tmp_path / "resources").mkdir()
        (tmp_path / "resources" / "app-update.yml").write_text("provider: github\n")
        assert probe_electron(tmp_path).self_update is True

    def test_detects_run_as_node_in_shell_script(self, tmp_path: Path) -> None:
        (tmp_path / "bin").mkdir()
        (tmp_path / "bin" / "node").write_text("#!/bin/bash\nELECTRON_RUN_AS_NODE=1 exec ./x\n")
        assert probe_electron(tmp_path).run_as_node is True


class TestDecision:
    def test_system_when_all_checks_pass(self, tmp_path: Path) -> None:
        _write_app(tmp_path, strings=b"Electron/41.0.3")
        _write_node_module(tmp_path / "pty.node", napi=True)
        report = decide(probe_electron(tmp_path), official_available=True)
        assert report.decision is Decision.SYSTEM
        assert report.notes == ()

    def test_run_as_node_is_advisory_not_blocking(self, tmp_path: Path) -> None:
        """判定表把 ELECTRON_RUN_AS_NODE 列为提示项：不改变结论，只要求双入口启动器"""
        _write_app(tmp_path, strings=b"Electron/41.0.3")
        (tmp_path / "bin").mkdir()
        (tmp_path / "bin" / "node").write_text("#!/bin/bash\nELECTRON_RUN_AS_NODE=1 exec ./x\n")
        report = decide(probe_electron(tmp_path), official_available=True)
        assert report.decision is Decision.SYSTEM
        assert any("code.sh" in note for note in report.notes)
        # 提示项不得混进 reasons，否则会被读成捆绑依据
        assert not any("RUN_AS_NODE" in reason for reason in report.reasons)

    def test_bundle_ignores_advisory_note(self, tmp_path: Path) -> None:
        """已判 bundle 时提示项不再输出，避免与结论互相矛盾"""
        _write_app(tmp_path, strings=b"Electron/45.4.1")
        (tmp_path / "bin").mkdir()
        (tmp_path / "bin" / "node").write_text("#!/bin/bash\nELECTRON_RUN_AS_NODE=1 exec ./x\n")
        report = decide(probe_electron(tmp_path), official_available=False)
        assert report.decision is Decision.BUNDLE
        assert report.notes == ()

    def test_bundle_when_official_major_missing(self, tmp_path: Path) -> None:
        _write_app(tmp_path, strings=b"Electron/45.4.1")
        report = decide(probe_electron(tmp_path), official_available=False)
        assert report.decision is Decision.BUNDLE
        assert any("electron45" in r for r in report.reasons)

    def test_bundle_when_legacy_module_present(self, tmp_path: Path) -> None:
        _write_app(tmp_path, strings=b"Electron/41.0.3")
        _write_node_module(tmp_path / "nodegit.node", napi=False)
        report = decide(probe_electron(tmp_path), official_available=True)
        assert report.decision is Decision.BUNDLE
        assert any("传统 ABI" in r for r in report.reasons)

    def test_bundle_when_self_update_present(self, tmp_path: Path) -> None:
        _write_app(tmp_path, strings=b"Electron/41.0.3")
        (tmp_path / "resources").mkdir()
        (tmp_path / "resources" / "app-update.yml").write_text("provider: github\n")
        report = decide(probe_electron(tmp_path), official_available=True)
        assert report.decision is Decision.BUNDLE
        assert any("electron-updater" in r for r in report.reasons)

    def test_bundle_when_version_unknown(self, tmp_path: Path) -> None:
        _write_app(tmp_path)
        report = decide(probe_electron(tmp_path), official_available=True)
        assert report.decision is Decision.BUNDLE
        assert report.probe.major is None


class TestArchDetection:
    @pytest.mark.parametrize(
        ("elf", "expected"),
        [(_ELF_X86_64, "x86_64"), (_ELF_AARCH64, "aarch64")],
    )
    def test_reads_e_machine(self, tmp_path: Path, elf: bytes, expected: str) -> None:
        _write_app(tmp_path, elf=elf)
        arch = detect_arch(tmp_path)
        assert arch is not None and arch.value == expected

    def test_non_elf_returns_none(self, tmp_path: Path) -> None:
        (tmp_path / "app").write_bytes(b"#!/bin/sh\n")
        assert detect_arch(tmp_path) is None


class TestResolveRoot:
    def test_prefers_src_with_native_modules(self, tmp_path: Path) -> None:
        pkgbuild = _write_pkgbuild(tmp_path, 41)
        _write_node_module(tmp_path / "src" / "pty.node", napi=True)
        assert resolve_root(pkgbuild) == tmp_path / "src"

    def test_falls_back_to_pkg_with_app_binary(self, tmp_path: Path) -> None:
        pkgbuild = _write_pkgbuild(tmp_path, 41)
        _write_app(tmp_path / "pkg", strings=b"Electron/41.0.3")
        assert resolve_root(pkgbuild) == tmp_path / "pkg"

    def test_returns_none_when_unpacked_assets_missing(self, tmp_path: Path) -> None:
        pkgbuild = _write_pkgbuild(tmp_path, 41)
        assert resolve_root(pkgbuild) is None


class TestOfficialAvailability:
    def test_returns_false_when_pacman_missing(self) -> None:
        """非 Arch 宿主无法确认，判定必须退化为 bundle"""
        assert official_electron_available(41, pacman="/nonexistent/pacman") is False

    def test_returns_true_on_matching_exit_code(self, tmp_path: Path) -> None:
        """只看退出码：pacman 输出字段名随 locale 变化，不能匹配英文字段"""
        fake = _fake_pacman(tmp_path, exit_code=0, stdout="软件库 : extra\n")
        assert official_electron_available(43, pacman=str(fake)) is True

    def test_returns_false_on_nonzero_exit(self, tmp_path: Path) -> None:
        fake = _fake_pacman(tmp_path, exit_code=1, stdout="")
        assert official_electron_available(43, pacman=str(fake)) is False

    def test_exact_package_name_only(self, tmp_path: Path) -> None:
        """electron4 不得命中 electron40–49，参数须原样传给 pacman"""
        fake = _fake_pacman(tmp_path, exit_code=0, stdout="x : y\n", record=True)
        official_electron_available(4, pacman=str(fake))
        assert (tmp_path / "args.txt").read_text(encoding="utf-8") == "-Si electron4"

    def test_timeout_returns_false(self, tmp_path: Path) -> None:
        """pacman 等待数据库锁不设上限会挂住 CLI，超时必须退化为 bundle"""
        fake = tmp_path / "pacman"
        fake.write_text("#!/bin/sh\nsleep 5\n", encoding="utf-8")
        fake.chmod(0o755)
        assert official_electron_available(43, pacman=str(fake), timeout=0.2) is False
