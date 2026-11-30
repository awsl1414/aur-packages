# Design

## Context

makepkg 7.1.0 的 `/usr/share/makepkg/source.sh:59` 在下载前切到 `SRCDEST`。`source/file.sh:44` 以 `IFS=' ' read -a` 拆分代理命令；这不是 shell 词法分析，普通引号不能保护带空格的路径。之后 makepkg 在已拆好的参数中分别替换 `%u` / `%o`，调用代理，并将临时文件移到最终文件名。

## Goals / Non-Goals

代理与配方同目录的脚本绑定；URL、路径和输出名字始终走参数。不改变签名协议、URL、缓存、归档验证或运行时打包布局。

## Decisions

在 PKGBUILD 中导出 makepkg 的绝对 `startdir` 加上固定脚本名；代理使用固定 Bash 程序，仅用制表符分隔该程序内部的单词：

```bash
export _linuxqq_dlagent_script="${startdir}/linuxqq-get-url.sh"
# makepkg 先按 ASCII 空格拆词；\t 让固定 Bash 程序保留为一个参数。
DLAGENTS=($'https::/usr/bin/bash -c exec\t/usr/bin/bash\t"$_linuxqq_dlagent_script"\t"$@" linuxqq-dlagent --dlagent %u %o')
```

ANSI-C 引号把 `\t` 变成制表符，不展开 `$`。makepkg 按 ASCII 空格拆词时将整个 `-c` 程序留在一个参数里，也不解释原有双引号；子 Bash 才解析固定程序，并对变量和 `"$@"` 做带引号的展开。`linuxqq-dlagent` 占 `$0`，后续三项才是实际参数。变量内容不被再次解析，`%u` / `%o` 不在 `-c` 程序内，不使用 `eval`，不读取缓存中的脚本，也不改变工作目录（`.part` 仍写到缓存）。相比简单拼绝对路径，此写法支持有空格的配方目录；相比新建可执行文件作为跳板，无需新增任何打包源。

将脚本中所有 `python3 -c` 改为 `python3 -I -c`，包括独立调用模式。`-I` 排除当前目录及用户 site 路径，并忽略 `PYTHON*` 环境变量；使用的 `json` / `sys` 均属标准库。声明 `makedepends=('python')`；现有 curl 由 Arch 的 base-devel 依赖链提供，不在此次变更引入其他依赖调整。

## Risks / Trade-offs

- 代理字符串依赖当前 makepkg 的拆词契约 → 保留注释，并用真实 `makepkg --verifysource` 回归，而不只测试 Bash 命令本身。
- Python 隔离并不使整个构建环境隔离 → 仍信任构建工具、系统解释器及配方；不把该修复描述成任意不可信缓存或环境的沙箱。

## Evidence

在独立目录 `/tmp/qq-dlagent.0VLW67/` 中以 `test.sh` 和 PATH 前置的 `stub-curl` 验证 makepkg 7.1.0 下载路径；配方和签名脚本均为临时样本，不改仓库包、不联系 GetSign。`old-recipe-cache.trace.log` 捕获相对路径找不到脚本，curl 追踪为空。候选语法在普通配方默认缓存、普通配方外置缓存、含空格配方默认缓存、含空格配方与外置缓存四种情形均通过。外置缓存放有会退出失败的同名脚本，各下载目录放有会抛异常的 `json.py`。stub 记录 cookie → GetSign → 带签名的 URL，检查原样传递的 URL JSON 与包含空格、分号、`$(touch PWN)` 的 `.part` 名；最终文件 BLAKE2 通过，`.part` 和 `PWN` 均不存在。相应 `*.trace` 和 `*.trace.log` 留在临时目录。

## Migration Plan

无需配置迁移。同一 `pkgver` 下增加 `pkgrel`，更新签名脚本对应的通用 `b2sums` 项并重新生成 `.SRCINFO`，保留原归档名与三架构 BLAKE2 值。实施后仍须在实际配方上重放离线验证，再由维护者核对架构清单；计划阶段不联网签名、不发布。
