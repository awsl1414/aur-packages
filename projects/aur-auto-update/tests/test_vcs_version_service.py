"""VcsVersionService 单测：git ls-remote 输出的解析与失败分支。

用桩替换 ``asyncio.create_subprocess_exec``，不触真实网络也不依赖本机 git。
"""

import asyncio
from typing import Any

import pytest

from aur_auto_update.services.vcs_version_service import (
    VcsVersionError,
    VcsVersionService,
)

_REPO = "https://github.com/example/demo.git"
_FULL_SHA = "c1cb16713e6cc0f53c32d6c4b2b5c4d4903afe27"


class _FakeProc:
    """模拟已退出的子进程：communicate 返回预置 stdout/stderr"""

    def __init__(self, stdout: bytes, stderr: bytes, returncode: int) -> None:
        self._stdout = stdout
        self._stderr = stderr
        self.returncode = returncode
        self.killed = False

    async def communicate(self) -> tuple[bytes, bytes]:
        return self._stdout, self._stderr

    def kill(self) -> None:
        self.killed = True

    async def wait(self) -> int:
        return self.returncode


class _FakeHangingProc(_FakeProc):
    """永不返回的进程：触发超时分支"""

    async def communicate(self) -> tuple[bytes, bytes]:
        await asyncio.sleep(3600)
        return b"", b""


def _patch_exec(
    monkeypatch: pytest.MonkeyPatch, proc: _FakeProc
) -> dict[str, Any]:
    """替换 create_subprocess_exec，返回记录调用参数的字典"""
    recorded: dict[str, Any] = {}

    async def _fake_exec(*args: str, **kwargs: Any) -> _FakeProc:
        recorded["args"] = args
        recorded["kwargs"] = kwargs
        return proc

    monkeypatch.setattr(
        asyncio, "create_subprocess_exec", _fake_exec, raising=True
    )
    return recorded


async def test_probe_parses_head_sha(monkeypatch: pytest.MonkeyPatch) -> None:
    """HEAD 行解析出 40 位 SHA，按配置位数截断"""
    recorded = _patch_exec(
        monkeypatch, _FakeProc(f"{_FULL_SHA}\tHEAD\n".encode(), b"", 0)
    )
    sha = await VcsVersionService().probe(_REPO, "HEAD")
    assert sha == "c1cb167"
    # -- 分隔符：ref 以 - 开头时不能被 git 当作选项
    assert tuple(recorded["args"]) == ("git", "ls-remote", "--", _REPO, "HEAD")


async def test_probe_respects_short_sha_length(monkeypatch: pytest.MonkeyPatch) -> None:
    """short_sha_length 决定截断位数"""
    _patch_exec(monkeypatch, _FakeProc(f"{_FULL_SHA}\tHEAD\n".encode(), b"", 0))
    sha = await VcsVersionService().probe(_REPO, "HEAD", short_sha_length=12)
    assert sha == _FULL_SHA[:12]


async def test_probe_matches_branch_ref(monkeypatch: pytest.MonkeyPatch) -> None:
    """ref 为短分支名时匹配 refs/heads/<ref>，忽略其他分支"""
    output = (
        f"{'a' * 40}\trefs/heads/main\n"
        f"{_FULL_SHA}\trefs/heads/dev\n"
    ).encode()
    _patch_exec(monkeypatch, _FakeProc(output, b"", 0))
    assert await VcsVersionService().probe(_REPO, "dev") == "c1cb167"


async def test_probe_empty_output_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """输出为空（ref 不存在）→ 抛错且消息含仓库与 ref"""
    _patch_exec(monkeypatch, _FakeProc(b"", b"", 0))
    with pytest.raises(VcsVersionError, match="无法解析") as excinfo:
        await VcsVersionService().probe(_REPO, "HEAD")
    assert _REPO in str(excinfo.value) and "HEAD" in str(excinfo.value)


async def test_probe_nonzero_exit_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """命令失败 → 抛错并带上 git 的 stderr"""
    _patch_exec(
        monkeypatch,
        _FakeProc(b"", b"repository not found", 128),
    )
    with pytest.raises(VcsVersionError, match="repository not found"):
        await VcsVersionService().probe(_REPO, "HEAD")


async def test_probe_timeout_kills_process(monkeypatch: pytest.MonkeyPatch) -> None:
    """超时后杀掉子进程再抛错，避免 asyncio 退出时报进程仍在运行"""
    proc = _FakeHangingProc(b"", b"", 0)
    _patch_exec(monkeypatch, proc)
    with pytest.raises(VcsVersionError, match="超时"):
        await VcsVersionService(timeout=0.01).probe(_REPO, "HEAD")
    assert proc.killed is True


async def test_probe_git_missing_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """git 不可执行（OSError）→ 包装成 VcsVersionError，而不是裸 OSError"""

    async def _raise_oserror(*args: str, **kwargs: Any) -> _FakeProc:
        raise FileNotFoundError("git")

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _raise_oserror)
    with pytest.raises(VcsVersionError, match="无法执行 git"):
        await VcsVersionService().probe(_REPO, "HEAD")
