# Spec Delta

## Purpose

让单个包的更新失败只影响该包，其余包的更新照常发布到 AUR，同时保证失败不会被工作流的成功状态掩盖。

## ADDED Requirements

### Requirement: 单包失败不影响其余包的更新

更新工具 SHALL 让每个包的更新相互独立：某包失败不得阻止其他包完成更新，且失败包的 PKGBUILD 不被改写。

#### Scenario: 一个包取不到版本
- **WHEN** 多个包并行更新，其中一包的版本来源全部失败
- **THEN** 其余包完成各自的 PKGBUILD 改写，失败包的 PKGBUILD 与更新前逐字节一致

#### Scenario: 失败汇总
- **WHEN** 本轮有包失败
- **THEN** 运行结束时列出每个失败包及其原因，退出码为非零

### Requirement: 汇总文件只在更新完整跑完后生成

更新工具 SHALL 在指定 `--summary-file` 时，于更新流程结束后写出包含总数、成功包、无效包名与失败包及原因的 JSON，且该参数不改变退出码。

#### Scenario: 部分包失败
- **WHEN** 指定 `--summary-file` 且部分包失败
- **THEN** 汇总文件列出成功包与失败包及原因，退出码与未指定该参数时相同

#### Scenario: 更新中途崩溃
- **WHEN** 更新流程在结束前异常退出
- **THEN** 不生成汇总文件

### Requirement: 定时更新按包隔离失败

定时更新工作流 SHALL 把本轮失败的包排除出推送集合，其余有变更的包与 AUR 上尚不存在的新包照常生成 `.SRCINFO`、提交并推送。

#### Scenario: 一个包失败而其余包有更新
- **WHEN** 更新阶段部分包失败，且其余包的 PKGBUILD 已改写
- **THEN** 失败包不被提交也不推送 AUR，其余包被提交并推送

#### Scenario: 失败包是 AUR 上尚不存在的新包
- **WHEN** 新加入仓库的包首轮更新即失败
- **THEN** 该包不推送 AUR，其余包不受影响

#### Scenario: 更新阶段整体异常
- **WHEN** 更新进程未产出汇总文件（依赖、配置或进程崩溃）
- **THEN** 工作流在更新阶段失败，不探测变更，不推送任何包

### Requirement: 只提交成对的 PKGBUILD 与 .SRCINFO

工作流 SHALL 只提交成功生成 `.SRCINFO` 的包，且该包的 PKGBUILD 与 `.SRCINFO` 取自同一次更新。

#### Scenario: 部分包的 .SRCINFO 生成失败
- **WHEN** 推送集合中部分包的 `.SRCINFO` 生成失败
- **THEN** 只有其余包被提交并推送 AUR，失败包在仓库中保持原样

#### Scenario: PKGBUILD 与 .SRCINFO 无法配对
- **WHEN** 某包已生成 `.SRCINFO`，但取不到对应的更新后 PKGBUILD
- **THEN** 提交阶段失败，不提交任何不配对的组合

### Requirement: 工作流最终状态反映所有失败

两个工作流 SHALL 在末尾汇总状态：任一包更新失败或任一作业失败时，整个运行显示为失败并列出失败包。

#### Scenario: 部分包失败但其余包已推送
- **WHEN** 失败包已被隔离，其余包成功推送
- **THEN** 运行结果为失败，汇总作业逐条列出失败包与原因

#### Scenario: 全部成功或没有可推送内容
- **WHEN** 没有包失败，且各作业成功或因无内容而跳过
- **THEN** 运行结果为成功

### Requirement: 手动全量推送逐包隔离

手动 `Push to AUR` 工作流 SHALL 只推送成功生成 `.SRCINFO` 的包；被跳过的包让运行最终显示为失败。

#### Scenario: 部分包的 .SRCINFO 生成失败
- **WHEN** 手动触发全量推送，且部分包的 `.SRCINFO` 生成失败
- **THEN** 其余包被提交并推送 AUR，运行结果为失败
