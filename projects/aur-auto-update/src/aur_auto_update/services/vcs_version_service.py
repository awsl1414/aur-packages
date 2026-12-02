"""VCS 版本来源：用 ``git ls-remote`` 查询远端提交标识。

VCS 包没有发布产物，版本只能由远端提交决定。只做一次 ls-remote 而不克隆：
定时任务每 4 小时对每个 VCS 包查一次，全量克隆的成本随包数线性增长。
"""

import asyncio
import logging
import re

logger = logging.getLogger(__name__)

# 一行 ls-remote 输出：<40 位 SHA>\t<ref>。``refs/heads/x^{}``（解引用提交）
# 也落在这个形态里，不额外过滤——调用方按 ref 精确匹配
_LS_REMOTE_LINE_RE = re.compile(r"^(?P<sha>[0-9a-f]{40})\t(?P<ref>\S+)$")


class VcsVersionError(RuntimeError):
    """VCS 版本查询失败（git 缺失、远端不可达、输出不符）。"""


class VcsVersionService:
    """查询远端仓库指定 ref 指向提交的短 SHA。"""

    def __init__(self, timeout: float = 60.0) -> None:
        self._timeout = timeout

    async def probe(self, repo: str, ref: str, short_sha_length: int = 7) -> str:
        """返回 ``repo`` 中 ``ref`` 指向提交的前 ``short_sha_length`` 位 SHA。

        失败一律抛 ``VcsVersionError``（消息含仓库与 ref）：调用方据此把该包记为
        失败，不影响同批其他包。
        """
        args = ["git", "ls-remote", "--", repo, ref]
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as e:
            raise VcsVersionError(f"无法执行 git ls-remote（{repo} {ref}）: {e}") from e

        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(), timeout=self._timeout
            )
        except TimeoutError as e:
            # 子进程还挂在网络上，必须杀掉，否则 asyncio 退出时报「进程仍在运行」
            try:
                proc.kill()
            finally:
                await proc.wait()
            raise VcsVersionError(
                f"git ls-remote 超时（{self._timeout:.0f}s，{repo} {ref}）"
            ) from e

        if proc.returncode != 0:
            detail = stderr.decode("utf-8", errors="replace").strip()
            raise VcsVersionError(
                f"git ls-remote 失败（{repo} {ref}，退出码 {proc.returncode}）: {detail}"
            )

        text = stdout.decode("utf-8", errors="replace")
        full_sha = _parse_sha(text, ref)
        if full_sha is None:
            raise VcsVersionError(f"git ls-remote 输出无法解析（{repo} {ref}）: {text!r}")
        return full_sha[:short_sha_length]


def _parse_sha(output: str, ref: str) -> str | None:
    """从 ls-remote 输出中取匹配 ``ref`` 的 SHA。

    ``ref=HEAD`` 时 git 返回 ``<sha>\tHEAD``；``ref`` 为分支/tag 时既可能是全名
    （``refs/heads/main``）也可能是短名（``main``），按「ref 本身或 refs/<x>/<ref>」
    匹配，避免 ``main`` 同时命中 ``refs/heads/main`` 与 ``refs/tags/main`` 以外的项。
    """
    wanted = {ref} if ref.startswith("refs/") else {ref, f"refs/heads/{ref}", f"refs/tags/{ref}"}
    for line in output.splitlines():
        match = _LS_REMOTE_LINE_RE.match(line.strip())
        if match is None:
            continue
        name = match.group("ref")
        if name in wanted or name.removesuffix("^{}") in wanted:
            return match.group("sha")
    return None
