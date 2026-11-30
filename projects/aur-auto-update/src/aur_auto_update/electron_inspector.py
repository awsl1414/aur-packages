"""Electron 应用打包方案判定。

实现 ``docs/electron-packaging.md`` 第一节的判定表：读上游 Electron 版本、
查 Arch 官方是否提供同主版本包、扫描原生模块的 ABI 类型，给出
``system`` / ``bundle`` 结论。

输入是已解包的产物目录（``src/`` 或 ``pkg/``），未解包时无法判定——文件扫描
与二进制探测都依赖真实文件，不做远程探测。
"""

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from aur_auto_update.constants import ArchEnum

# 主二进制里的版本串；Electron 打包的二进制都带 "Electron/<ver>"
_ELECTRON_VERSION_RE = re.compile(rb"Electron/(\d+\.\d+\.\d+)")
# 上游可能自带的纯文本版本文件
_VERSION_FILE_CANDIDATES = ("version", "electron/version")
# 原生模块的两种注册符号：N-API 与 ABI 绑定
_NAPI_MARK = b"napi_register_module_v1"
_LEGACY_MARKS = (b"node_module_register", b"node_register_module_v1")
# 能证明上游使用 electron-updater 的特征文件
_SELF_UPDATE_MARKER = "app-update.yml"

# PKGBUILD 中标记上游 Electron 主版本的变量名，可减少一次二进制扫描。
# 同时接受文档里的 _electron 与更长的 _electronversion，避免文档写法被静默忽略
_ELECTRON_VAR_RE = re.compile(r"^_electron(?:version)?=(\d+)\s*$", re.MULTILINE)


class Decision(Enum):
    """判定结论"""

    SYSTEM = "system"
    BUNDLE = "bundle"


class NativeModuleKind(Enum):
    """原生模块的 ABI 类型"""

    NAPI = "napi"
    LEGACY = "legacy"


@dataclass(frozen=True)
class NativeModule:
    """一个原生模块的扫描结果"""

    path: Path
    kind: NativeModuleKind


@dataclass(frozen=True)
class ElectronProbe:
    """上游 Electron 的实际信息。"""

    version: str | None
    major: int | None
    app_dir: Path | None
    native_modules: tuple[NativeModule, ...] = field(default_factory=tuple)
    run_as_node: bool = False
    self_update: bool = False

    @property
    def legacy_modules(self) -> tuple[NativeModule, ...]:
        return tuple(m for m in self.native_modules if m.kind is NativeModuleKind.LEGACY)


@dataclass(frozen=True)
class ElectronReport:
    """判定结果与依据。

    ``reasons`` 是得出该结论的原因；``notes`` 不改变结论，只提醒落地时要注意的事项。
    """

    decision: Decision
    probe: ElectronProbe
    official_major_available: bool
    reasons: tuple[str, ...]
    notes: tuple[str, ...] = field(default_factory=tuple)


def _read_strings(path: Path, needles: tuple[bytes, ...]) -> set[bytes]:
    """在文件内容中查找目标子串，返回命中的子串集合。

    直接读整个文件对数百 MB 的二进制开销过大，因此分块扫描；每块保留
    ``max(len(n) for n in needles) - 1`` 字节的重叠，避免命中被块边界截断。
    """
    overlap = max(len(n) for n in needles) - 1
    tail = b""
    hits: set[bytes] = set()
    with path.open("rb") as f:
        while chunk := f.read(4 * 1024 * 1024):
            window = tail + chunk
            hits.update(n for n in needles if n in window)
            if len(hits) == len(needles):
                return hits
            tail = window[-overlap:] if overlap else b""
    return hits


def _find_app_binary(root: Path) -> Path | None:
    """定位 Electron 主二进制。

    Electron 分发的主二进制与其运行时同目录，且是其中最大的 ELF 文件；
    不按文件名匹配——上游会把二进制改成自己的产品名（``zcode``、``trae``）。
    """
    best: Path | None = None
    best_size = 0
    for path in root.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size <= best_size:
            continue
        with path.open("rb") as f:
            if f.read(4) != b"\x7fELF":
                continue
        best, best_size = path, size
    return best


def _search_chunked(path: Path, pattern: re.Pattern[bytes], *, chunk: int = 8 << 20) -> str | None:
    """分块扫描文件，返回首个正则命中的捕获组。

    每块保留 ``pattern`` 可能命中长度的重叠，否则跨块边界的版本串会漏检
    （``_read_strings`` 出于同样原因保留重叠）。
    """
    overlap = 128
    tail = b""
    with path.open("rb") as f:
        while data := f.read(chunk):
            window = tail + data
            match = pattern.search(window)
            if match:
                return match.group(1).decode()
            tail = window[-overlap:]
    return None


def _find_version(root: Path, pkgbuild: Path | None = None) -> str | None:
    """读取上游 Electron 版本。

    顺序：PKGBUILD 的 ``_electronversion`` / ``_electron``（上游主版本已是既成
    事实，且免去扫描数百 MB 二进制）→ 纯文本 version 文件 → 主二进制字符串。
    """
    if pkgbuild is not None and pkgbuild.is_file():
        match = _ELECTRON_VAR_RE.search(pkgbuild.read_text(encoding="utf-8", errors="ignore"))
        if match:
            return match.group(1)
    # 只认分发根目录/Electron 安装目录下的 version 文件。限制深度是必要的：
    # app 内 node_modules/*/version 是依赖包版本，递归匹配会读成 Electron 主版本
    # （实测某应用首批命中 1.0.0，判定因「主版本 1」直接退化为 bundle）
    for depth in range(1, 5):
        for rel in _VERSION_FILE_CANDIDATES:
            for candidate in root.glob("/".join(["*"] * (depth - 1) + [rel])):
                if not candidate.is_file():
                    continue
                text = candidate.read_text(encoding="utf-8", errors="ignore").strip()
                if re.fullmatch(r"\d+\.\d+\.\d+", text):
                    return text
    binary = _find_app_binary(root)
    if binary is None:
        return None
    return _search_chunked(binary, _ELECTRON_VERSION_RE)


def _scan_native_modules(root: Path) -> tuple[NativeModule, ...]:
    """扫描全部 ``.node`` 文件并归类 ABI 类型。"""
    modules: list[NativeModule] = []
    for path in sorted(root.rglob("*.node")):
        if not path.is_file():
            continue
        hits = _read_strings(path, (_NAPI_MARK, *_LEGACY_MARKS))
        if _NAPI_MARK in hits:
            kind = NativeModuleKind.NAPI
        elif any(m in hits for m in _LEGACY_MARKS):
            kind = NativeModuleKind.LEGACY
        else:
            # 无法归类时不视为风险：既无 N-API 也无传统注册符号，
            # 通常是被静态链接或非模块插件，不具备 ABI 约束
            continue
        modules.append(NativeModule(path=path, kind=kind))
    return tuple(modules)


def _is_shell_script(path: Path) -> bool:
    """按 shebang 判定是否 shell 脚本。

    不能按扩展名过滤：上游常把包装脚本命名为无扩展名的 ``bin/node``、
    ``bin/<appname>``，这些正是 ELECTRON_RUN_AS_NODE 的使用点。
    """
    try:
        with path.open("rb") as f:
            first = f.readline(128)
    except OSError:
        return False
    return first.startswith(b"#!") and b"sh" in first


def _uses_run_as_node(root: Path) -> bool:
    """检测启动脚本是否以 ELECTRON_RUN_AS_NODE 方式复用 Electron。

    只看 shell 脚本，避免把二进制里的偶然字符串当证据。
    """
    needle = b"ELECTRON_RUN_AS_NODE"
    for path in root.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            if path.stat().st_size > 256 * 1024:
                continue
        except OSError:
            continue
        if not _is_shell_script(path):
            continue
        if _read_strings(path, (needle,)) == {needle}:
            return True
    return False


def _has_self_update(root: Path) -> bool:
    """检测上游是否内置 electron-updater 自更新。

    不能只看 root 下的固定相对路径：deb/tarball 解包后应用位于
    ``src/opt/<App>/`` 或 ``src/usr/lib/<App>/``，``resources/app-update.yml``
    是嵌套的，固定路径会漏判。
    """
    return next(root.rglob(_SELF_UPDATE_MARKER), None) is not None


def official_electron_available(
    major: int, *, pacman: str = "pacman", timeout: float = 15.0
) -> bool:
    """查询本机 pacman 同步数据库是否提供 ``electron<major>``。

    用 ``-Si`` 而非 ``-Ssq``：后者是正则搜索，``electron4`` 会同时命中
    electron40–electron49。结论只看退出码——pacman 的输出字段名随 locale
    变化（中文环境为「软件库」），匹配英文 ``Repository`` 会在非英文
    locale 下恒为 False。

    ``-Si`` 需要同步数据库的共享锁。另一个 pacman 正在升级时会一直等待，
    因此必须设超时；超时或 pacman 不可用（非 Arch 宿主、CI 容器）都返回
    False：无法确认就不建议替换，交由调用方走捆绑方案。
    """
    if shutil.which(pacman) is None:
        return False
    try:
        completed = subprocess.run(
            [pacman, "-Si", f"electron{major}"],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except (subprocess.TimeoutExpired, OSError):
        return False
    return completed.returncode == 0 and bool(completed.stdout.strip())


def probe_electron(root: Path, *, pkgbuild: Path | None = None) -> ElectronProbe:
    """扫描解包目录，收集上游 Electron 的事实。"""
    version = _find_version(root, pkgbuild)
    major = int(version.split(".")[0]) if version else None
    return ElectronProbe(
        version=version,
        major=major,
        app_dir=_find_app_binary(root),
        native_modules=_scan_native_modules(root),
        run_as_node=_uses_run_as_node(root),
        self_update=_has_self_update(root),
    )


def decide(probe: ElectronProbe, *, official_available: bool) -> ElectronReport:
    """按判定表给出结论。

    判定表有两类条目，结论必须与 ``docs/electron-packaging.md`` 一致：

    - 命中即 **bundle**：主版本未知、官方无同主版本包、存在传统 ABI 原生模块、
      上游内置自更新
    - 不改变结论但需提示：``ELECTRON_RUN_AS_NODE``——这类应用仍可用系统
      Electron，只是启动器要按官方 ``code.sh`` 的写法区分 GUI 与 CLI 两种入口，
      因此只进 ``notes`` 而不进 ``reasons``
    """
    reasons: list[str] = []

    if probe.major is None:
        return ElectronReport(
            decision=Decision.BUNDLE,
            probe=probe,
            official_major_available=official_available,
            reasons=("未能识别上游 Electron 主版本，无法保证与系统包兼容",),
        )

    if not official_available:
        reasons.append(f"Arch 官方未提供 electron{probe.major}")

    if probe.legacy_modules:
        names = ", ".join(m.path.name for m in probe.legacy_modules[:3])
        reasons.append(
            f"{len(probe.legacy_modules)} 个原生模块绑定传统 ABI（如 {names}），不能跨 Electron 主版本"
        )

    if probe.self_update:
        reasons.append("上游内置 electron-updater，自更新会拉回完整运行时")

    if reasons:
        return ElectronReport(
            decision=Decision.BUNDLE,
            probe=probe,
            official_major_available=official_available,
            reasons=tuple(reasons),
        )

    abi = "全部原生模块为 N-API" if probe.native_modules else "未发现带 ABI 约束的原生模块"
    notes: list[str] = []
    if probe.run_as_node:
        notes.append("上游使用 ELECTRON_RUN_AS_NODE，启动器需按官方 code.sh 区分 GUI 与 CLI 入口")

    return ElectronReport(
        decision=Decision.SYSTEM,
        probe=probe,
        official_major_available=True,
        reasons=(abi,),
        notes=tuple(notes),
    )


def _looks_like_app(root: Path) -> bool:
    """判断目录是否含 Electron 分发的特征产物。

    仅凭 ``.node`` 或版本文件会漏掉纯 JS 应用（无原生模块、版本串也识别
    不出来），这类目录确实已解包，报「未解包」会误导。
    """
    markers = ("app.asar", "resources.pak", "chrome-sandbox")
    for path in root.rglob("*"):
        name = path.name
        if name.endswith(".node") or name in markers:
            return True
    return False


def resolve_root(pkgbuild: Path) -> Path | None:
    """由 PKGBUILD 定位已解包产物目录。

    makepkg 的产物在 ``src/``；本仓库的包也可能被手工解包到 ``pkg/``。
    只取含 Electron 特征产物的那个，避免把空目录或无关缓存当成本体。
    """
    base = pkgbuild.parent
    for candidate in (base / "src", base / "pkg"):
        if candidate.is_dir() and _looks_like_app(candidate):
            return candidate
    return None


def detect_arch(root: Path) -> ArchEnum | None:
    """从解包产物推断架构，用于提示 PKGBUILD 的 arch 字段是否遗漏。"""
    binary = _find_app_binary(root)
    if binary is None:
        return None
    with binary.open("rb") as f:
        header = f.read(20)
    if header[:4] != b"\x7fELF":
        return None
    machine = int.from_bytes(header[18:20], "little")
    return {0x3E: ArchEnum.X86_64, 0xB7: ArchEnum.AARCH64}.get(machine)
