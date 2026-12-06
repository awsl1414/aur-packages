# Spec Delta

## Purpose

让维护者能从 CI 手动触发、只对指定的一个或多个包执行版本检查与 PKGBUILD 回写，输入错误在更新前暴露，
且不把检查结果自动发布到 AUR。

## ADDED Requirements

### Requirement: 手动指定包的检查入口

`Update Packages` 工作流的手动触发 SHALL 接受一个可选的包名列表输入，逗号或空格分隔；
提供输入时只有这些包进入更新流程。

#### Scenario: 指定一个或多个包
- **WHEN** 手动触发并输入 `rustmusic linuxqq-nt`
- **THEN** 只有 `rustmusic` 与 `linuxqq-nt` 进入更新流程，其余包不被检查也不被提交

#### Scenario: 输入为空
- **WHEN** 手动触发且不填包名
- **THEN** 按现有语义检查全部启用的包

#### Scenario: 用配置键或目录名指定
- **WHEN** 输入的包名是 `config.yaml` 配置键或 `packages/` 目录名
- **THEN** 两种写法都解析到同一个包，即使该包的配置键与目录名不同

### Requirement: 包名在更新前校验

工作流 SHALL 在更新开始前校验输入：未知包名、已禁用的包或 PKGBUILD 缺失时，运行失败并逐条
列出问题与可用包名，不进入更新流程。

#### Scenario: 输入未知包名
- **WHEN** 输入包含不在 `config.yaml` 中的包名
- **THEN** 运行在更新前失败，注解列出该包名与可用包名，不产生任何提交

#### Scenario: 输入已禁用的包
- **WHEN** 输入的包在 `config.yaml` 中为 `enable: false`
- **THEN** 运行在更新前失败并指出该包已禁用

### Requirement: 指定包运行的范围与失败隔离

指定包运行时，变更探测、`.SRCINFO` 生成、提交与 AUR 推送 SHALL 只作用于选中的包；失败隔离与最终
状态判定与定时运行一致。

#### Scenario: 选中的包部分失败
- **WHEN** 选中的若干包中有一个取版本失败
- **THEN** 其余包照常回写并提交，运行显示为失败并列出失败包

#### Scenario: 选中包无更新
- **WHEN** 选中的包都没有新版本
- **THEN** 不产生提交，运行显示为成功

#### Scenario: 未选中的包有历史残留改动
- **WHEN** 未选中的包目录存在未提交的 PKGBUILD 改动
- **THEN** 该包不被提交也不被推送

#### Scenario: 选中的包有更新
- **WHEN** 选中的包版本前进，或选中的是新包且 AUR 上尚不存在
- **THEN** 该包被提交并推送 AUR，与定时运行的处理方式相同

### Requirement: 推送 AUR 的判定与触发方式无关

系统 SHALL 对定时运行、留空的手动运行与指定包的手动运行采用同一推送判定：本轮有包被更新或需要
首次发布时，这些包 SHALL 被推送 AUR。

#### Scenario: 指定包手动运行产生更新
- **WHEN** 手动指定包并使其版本前进
- **THEN** 该包被推送 AUR，不需要额外运行 `Push to AUR`

#### Scenario: 定时运行产生更新
- **WHEN** 定时运行回写了若干包
- **THEN** 这些包被推送 AUR，行为与本次改动前一致

### Requirement: 手动运行与定时运行不并发写仓库

两个触发路径 SHALL 处于同一并发组；手动运行 MUST NOT 取消进行中的定时运行。

#### Scenario: 定时运行进行中触发手动检查
- **WHEN** 定时更新正在运行，维护者触发手动检查
- **THEN** 手动检查进入排队，定时运行继续直至结束
