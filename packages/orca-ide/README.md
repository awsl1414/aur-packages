# orca-ide

[Orca](https://github.com/stablyai/orca) —— Stably AI 的并行 agent 开发环境（Electron），
从上游 GitHub Releases 的 deb 安装包打包。

## Install

```bash
paru -S orca-ide
```

与 AUR 上同一上游的 `orca-ide-bin`、`onorca-bin`、`stably-orca`、`stably-orca-bin`、
`stably-orca-git` 互斥，安装时会自动替换。

依赖独立安装的 `electron45`。没有官方包时，AUR 的 `electron45-bin` 可以满足该依赖；
已安装的 AUR 提供者不会仅因官方仓库收录同名包而自动迁移。

## 使用

```bash
orca-ide                      # 图形界面
orca-ide status               # 检查运行时状态
orca-ide serve                # 无窗口的 headless 运行时
orca-ide agent-context        # 打印可供 agent 使用的命令清单
```

同一个 `orca-ide` 命令兼作 GUI 与 CLI，`--help` 列出全部子命令。

## 数据目录

`~/.config/orca`：项目、会话、GitHub 凭据与终端历史。

请通过包管理器升级，不使用应用内安装器。该包不参加定时发布：每次上游升级都要核对
Electron 主版本、原生模块和 GUI/CLI 启动契约，再发布新配方。

## Feedback

Issues and pull requests are welcome at [GitHub](https://github.com/awsl1414/aur-packages).

If this package helps you, consider giving us a ⭐!
