# Spec Delta

## Purpose

为 Orca 的菜单入口定义桌面启动行为，避免把只提供 CLI 的命令当作图形启动器。

## ADDED Requirements

### Requirement: 菜单入口打开图形界面

包 SHALL 在 `.desktop` 的 `Exec` 中使用包装提供的图形入口，启动后出现 Orca 主窗口。

#### Scenario: 从菜单启动
- **WHEN** 用户在桌面菜单点击 Orca，且当前没有运行中的实例
- **THEN** 出现 Orca 主窗口

#### Scenario: 已有实例
- **WHEN** 用户再次从菜单点击 Orca，且已有实例在运行
- **THEN** 唤醒已有窗口，不启动第二个图形进程

#### Scenario: 带参数启动
- **WHEN** 桌面环境按文件关联或 `x-scheme-handler/orca` 向 `Exec` 追加文件路径或 `orca://` URI
- **THEN** 该参数交给 Orca 处理，启动流程不报未知命令错误

### Requirement: CLI 入口保持独立

包 SHALL 保留 `/usr/bin/orca-ide` 为上游 CLI，行为与上游一致。

#### Scenario: 终端执行 CLI
- **WHEN** 用户执行 `orca-ide status` 或 `orca-ide open`
- **THEN** 分别返回运行状态与拉起图形界面，不改变参数解析

### Requirement: 与其他打包形态互斥

包 SHALL 与同一应用的其他 AUR 打包形态互斥，包括提供 `orca-ide` 并提供同一 `/opt/Orca` 的包。

#### Scenario: 安装冲突包
- **WHEN** 用户已安装 `orca-ide-bin`、`orca-ade-bin`、`onorca-bin`、`stably-orca`、`stably-orca-bin` 或 `stably-orca-git` 之一
- **THEN** 安装本包时 pacman 要求先移除该包

### Requirement: 文档与产物一致

包 SHALL 让 `.SRCINFO` 与 `PKGBUILD` 同步，并让 README 的启动说明与实测行为一致。

#### Scenario: 校验产物
- **WHEN** 运行 `makepkg --printsrcinfo` 并与 `.SRCINFO` 比较
- **THEN** 两者无差异，且 README 中列出的每个命令都能以描述的方式工作
