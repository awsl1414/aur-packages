# Design

## Context

上游 deb 有两个可执行入口：`/opt/Orca/orca-ide` 是 Electron 主二进制，`/opt/Orca/resources/bin/orca-ide` 是给无桌面主机用的 CLI shim。shim 用 `ELECTRON_RUN_AS_NODE=1` 跑 `out/cli/index.js`，命令解析见 `out/cli/index.js` 与 `out/cli/specs/core.js`：无参数打印帮助，`open` 子命令才拉起图形界面。既有 `.desktop` 直接调用 Electron 主二进制，`Exec=/opt/Orca/orca-ide %U`。

`docs/electron-packaging.md` 的原规则要求 `Exec=` 指向 `/usr/bin/` 下的启动器且不留 `/opt/...` 绝对路径。这条规则对 `z-code` 等「`/usr/bin/<name>` 是包装脚本」的包成立，对本包不成立。

## 实测结果

| 入口 | 无参数 | 带文件参数 | 带 `orca://` | 备注 |
| --- | --- | --- | --- | --- |
| `/usr/bin/orca-ide`（CLI shim） | 打印帮助后退出 | `Unknown command` | `Unknown command` | 不开窗 |
| `/opt/Orca/orca-ide`（Electron） | 建窗 | 建窗并加载文件 | 建窗 | 隔离 HOME 下验证 |
| `/usr/bin/orca-ide-gui`（新增链接到 Electron） | 建窗 | 建窗 | 建窗 | 经 symlink 调用同样正常 |

单实例与 `orca://` 由 Electron 主进程处理，`second-instance` 已出现在 `app.asar` 中；菜单多次点击不会起第二个窗口。

## 决策

- 保留 `/usr/bin/orca-ide` 指向上游 CLI shim。上游文档、`orca-cli` 技能和本仓库 README 都以该名字调用 CLI，改语义会影响外部调用方。
- 新增 `/usr/bin/orca-ide-gui` 指向 Electron 主二进制，原因是不在包内写包装脚本，链接一眼可见目标，且与上游 `postinst` 建链接的手法一致。
- `.desktop` 的 `Exec` 用 `/usr/bin/orca-ide-gui %U`。用绝对路径而不是裸命令名，避免用户 PATH 中同名程序抢先。
- `docs/electron-packaging.md` 改为「指向图形入口」并补 CLI shim 情形，因为这次的错误源于规范本身缺少这个前提。

## 未采用的做法

- **`Exec=/opt/Orca/orca-ide %U` 原样恢复**：能工作，但违反仓库「不留上游 `/opt` 绝对路径」的约定，也与其它 Electron 包不一致。
- **`Exec=/usr/bin/orca-ide open %U`**：`open` 不接受文件与 URI 参数，实测报 `Unknown command: open <path>`，并丢掉文件关联。
- **改 CLI shim 让无参数开窗**：会破坏 `orca status --json` 的探测语义和 `orca-cli` 技能约定，且修改的是上游文件。
- **`provides=(orca-ide)`**：会让本包与 `orca-ide-bin` 的 `provides` 互相满足，pacman 的冲突判定变复杂；`conflicts` 已足够表达互斥。

## 风险

- `.desktop` 用 `%U` 依赖 Electron 主进程处理 URI；若上游未来把单实例或协议处理移到 shim，需要重新实测菜单入口。验证方式是 `gtk-launch orca-ide` 与 `xdg-open orca://...`。
- 新 `conflicts` 不影响已装用户，除非他们当前装着 `orca-ade-bin`；pacman 会在升级时提示二者选一。

## Migration Plan

无需迁移。升级到 `pkgrel=2` 后菜单入口自动生效；已用应用内更新器覆盖过 `/opt/Orca` 的用户需重装本包恢复文件归属。
