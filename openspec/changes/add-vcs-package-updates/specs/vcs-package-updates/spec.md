# Spec Delta

## ADDED Requirements

### Requirement: VCS 包的配置声明

包配置 SHALL 支持可选的 `vcs` 段，用于声明该包的版本来自版本控制系统而非发布产物。

`vcs` 段 SHALL 至少包含远程仓库 URL 与提交标识的比对长度；配置了 `vcs` 的包
MUST 视为 VCS 包，其版本获取一律走 VCS 路径。

#### Scenario: 声明一个 git 包
- **WHEN** 某包在 `config.yaml` 中配置了 `vcs`，给出仓库 URL
- **THEN** 该包被识别为 VCS 包，更新流程不请求 metadata API

#### Scenario: 同时配置 vcs 与 github
- **WHEN** 某包同时配置了 `vcs` 和 `github`
- **THEN** 配置加载以错误终止，错误信息指出两者互斥

#### Scenario: 未配置 vcs
- **WHEN** 某包没有 `vcs` 段
- **THEN** 该包按既有路径更新（metadata 优先，必要时 github 回退），行为不变

### Requirement: VCS 包的版本判定

VCS 包的远端版本 SHALL 由仓库最新提交的标识决定，与 PKGBUILD 中 `pkgver`
所记录的提交标识比较。

版本判定 SHALL 使用配置给出的比对长度截取，只比较前缀；远端标识与 PKGBUILD
记录不一致即视为有新版本。

#### Scenario: 上游有新提交
- **WHEN** 远端最新提交的短标识与 PKGBUILD 当前 `pkgver` 中记录的标识不同
- **THEN** 系统判定该包有新版本

#### Scenario: 上游没有新提交
- **WHEN** 远端最新提交的短标识与 PKGBUILD 当前 `pkgver` 中记录的标识相同
- **THEN** 系统判定该包已是最新，不修改 PKGBUILD

#### Scenario: 远端不可达
- **WHEN** 查询远端仓库失败（网络错误、仓库不存在、认证失败）
- **THEN** 该包本次更新记为失败，PKGBUILD 不被修改，其余包继续更新

### Requirement: VCS 包更新时改动的字段

VCS 包判定有新版本时，系统 SHALL 更新 `pkgver` 并把 `pkgrel` 重置为 1。

系统 MUST NOT 改写 VCS 包的 `source` 字段与校验和字段：VCS 源的校验和约定为
`SKIP`，`source` 由维护者手写。

#### Scenario: 有新版本时的写入
- **WHEN** VCS 包判定有新版本
- **THEN** `pkgver` 被改写为新提交推导出的版本，`pkgrel` 为 1

#### Scenario: 校验和字段保持原样
- **WHEN** VCS 包完成版本更新
- **THEN** PKGBUILD 中的 `sha256sums`/`b2sums` 等字段保持原有内容不变

#### Scenario: source 字段保持原样
- **WHEN** VCS 包完成版本更新
- **THEN** PKGBUILD 中的 `source` 条目（含 `::git+https://` 形式）保持原样

### Requirement: VCS 包的版本格式

VCS 包的 `pkgver` SHALL 满足 PKGBUILD 对版本的字符约束，且随提交前进保持单调
可比较。

#### Scenario: 版本不含连字符
- **WHEN** 系统为 VCS 包生成新 `pkgver`
- **THEN** 结果中不含连字符 `-`，符合 PKGBUILD 的 pkgver 字符约束

#### Scenario: 新提交得到更大版本
- **WHEN** 远端出现更新提交，且提交序号增加
- **THEN** 新生成的 `pkgver` 按版本比较规则大于旧值

#### Scenario: 旧版本缺少可识别的短 SHA
- **WHEN** PKGBUILD 当前 `pkgver` 不是「`r<计数>` 或 8 位日期」加分界点加短 SHA 的形态
- **THEN** 系统生成 `r<秒级时间戳>.<短 SHA>` 形式的新版本，且该结果可被后续检查
  识别为含短 SHA 的版本
