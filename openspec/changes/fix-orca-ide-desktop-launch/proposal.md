# Proposal

## Why

`orca-ide` 1.4.287-1 的菜单入口打不开窗口：`.desktop` 的 `Exec` 被改成 `/usr/bin/orca-ide %U`，而该路径是上游 deb 的 CLI shim，无参数时只打印命令帮助后退出（`ELECTRON_RUN_AS_NODE=1 exec <electron> out/cli/index.js "$@"`），传文件或 `orca://` URI 时报 `Unknown command`。上游原始 `Exec=/opt/Orca/orca-ide %U` 直启 Electron 主二进制，实测能正常建窗并接过 `%U` 参数。1.4.284-1 及更早版本用上游原值，问题由将通用规则套用到 CLI-first 应用引入。

## What Changes

- 新增 `/usr/bin/orca-ide-gui`，指向 `/opt/Orca/orca-ide`；`.desktop` 的 `Exec` 改为 `/usr/bin/orca-ide-gui %U`。`/usr/bin/orca-ide` 保持 CLI shim 不变。
- `conflicts` 增加 `orca-ade-bin`：该包与 `onorca-bin` 一样提供 `orca-ide`、声明与本包互斥，且装的是同一上游 deb 的 `/opt/Orca`。包 README 同步列出。
- `pkgrel` 递增到 2；`pkgver`、`source`、校验和、其余包内容不变。
- `docs/electron-packaging.md` 的桌面集成规则补充 CLI shim 情形：`Exec` 不得指向无参数不出窗口的命令，另装图形入口。
- 包 README 的「使用」改为菜单直接开窗、终端 `orca-ide open` 开窗，并说明 `/usr/bin/orca-ide-gui`。

## Capabilities

### New Capabilities

- `orca-ide-desktop-launch`: 菜单入口、文件关联与 `orca://` 协议必须打开图形界面；终端 `orca-ide open` 同样可用；CLI 行为不变。

### Modified Capabilities

无。

## Impact

只涉及 `packages/orca-ide/` 的 `PKGBUILD`、`.SRCINFO`、`README.md` 和 `docs/electron-packaging.md`。不改 `config.yaml`、`packages.toml`、HTTP API、CLI 参数或自动更新策略（该包 `enable: false`，仍不参与自动更新）。

对外变化是 `.desktop` 的 `Exec` 值和新增的 `/usr/bin/orca-ide-gui` 链接；菜单入口的调用方式不变，无需用户迁移。新 `conflicts` 只让 pacman 在同时安装 `orca-ade-bin` 时要求二选一，与已有 `onorca-bin` 的处理一致。
