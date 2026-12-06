# Spec Delta

## Purpose

让国内部署的元数据服务承担「下载慢」这一侧的校验和计算，境外 CI 直接取用；取不到时退回本地下载，
计算位置的选择只有一处开关，且失败不会连带版本采集。

## ADDED Requirements

### Requirement: 计算位置由包级配置决定

系统 SHALL 以 `packages.toml` 中包的 `compute_hashes` 为唯一开关决定校验和在哪一侧计算；未声明或为
false 时保持「只采集版本与 URL、由更新工具下载计算」，为 true 时由本服务计算。系统 MUST NOT 在
`config.yaml` 或其他位置提供第二个开关。

#### Scenario: 未开启计算
- **WHEN** 某包未声明 `compute_hashes` 或其值为 false
- **THEN** 采集不下载安装包体，查询响应的 `hashes` 为 `null`

#### Scenario: 开启计算
- **WHEN** 某包声明 `compute_hashes = true`
- **THEN** 每次采集下载其各架构安装包并计算校验和，查询响应携带 `hashes`

### Requirement: 期望的计算位置随响应可见

系统 SHALL 在查询响应中提供布尔字段 `hashes_expected`：为 `true` 表示该包声明了
`compute_hashes = true`，本服务承诺在快照中提供校验和；为 `false` 表示未声明或为 false，校验和
由消费方下载计算。该字段 MUST 由 `entry.compute_hashes` 直接投影，不得引入第二份配置或开关。

字段语义 MUST 只描述「本服务是否承诺提供校验和」这一包级事实，不得编码计算发生在哪一侧、
由哪个进程或哪种方式产生；后续实现变化以新增独立字段表达，不改本字段含义。

#### Scenario: 开启计算的包
- **WHEN** 某包声明 `compute_hashes = true`
- **THEN** 响应的 `hashes_expected` 为 `true`

#### Scenario: 未开启计算的包
- **WHEN** 某包未声明 `compute_hashes` 或其值为 false
- **THEN** 采集不下载安装包体，响应 `hashes` 为 `null`，`hashes_expected` 为 `false`

### Requirement: 校验和随快照提供全部受支持算法

开启计算的包，系统 SHALL 在一次下载中算出 `b2`、`sha512`、`sha256` 三种校验和，随快照落库，并以
`hashes` 字段返回 `{架构: {算法: 小写十六进制}}`。算法集合 SHALL 与更新工具支持写入 PKGBUILD 的算法
一致，避免服务端算出的值因算法不在集合内而无法使用。

#### Scenario: 三种算法一次给出
- **WHEN** 查询一个开启计算且计算成功的包
- **THEN** 每个已计算架构的 `hashes` 同时包含 `b2`、`sha512`、`sha256`

#### Scenario: 更新工具的生效算法被覆盖
- **WHEN** 包级或全局配置把更新工具的哈希算法设为集合内任一算法
- **THEN** `hashes` 中存在该算法的值，更新工具无需下载

### Requirement: 校验和与同一快照的版本和 URL 对应

开启计算的包，系统 SHALL 每次采集都重新下载并计算，版本未变时也刷新 `hashes`，使同一响应中的
`version`、`urls` 与 `hashes` 指向同一批上游文件。系统 MUST NOT 在版本未变时沿用上一轮的校验和。

#### Scenario: 版本未变但文件被覆盖
- **WHEN** 上游在版本号不变的情况下覆盖了同名安装包（滚动发布）
- **THEN** 本轮采集刷新该架构的 `hashes`，响应给出新文件的校验和

#### Scenario: 版本变化
- **WHEN** 上游发布新版本
- **THEN** 同一快照中的 `version`、`urls` 与 `hashes` 一并更新

### Requirement: 计算失败不连坐版本采集

单个架构下载失败或无法定位 URL 时，系统 SHALL 只让该架构缺少 `hashes`，采集仍记为成功并返回版本
与 URL；失败 SHALL 记日志便于定位。系统 MUST NOT 因校验和计算失败把该包记为采集失败。

#### Scenario: 部分架构下载失败
- **WHEN** 开启计算的包有架构下载失败
- **THEN** 采集成功，该架构不在 `hashes` 中，其余架构照常提供

#### Scenario: 全部架构都无法计算
- **WHEN** 版本与 URL 采集成功，但所有架构的安装包都下载失败
- **THEN** 采集成功，`hashes` 为 `null` 或缺少全部架构，`hashes_expected` 仍为 `true`；
  更新工具回退本地下载，并把该回退记为异常（见 `checksum-algorithm`）

### Requirement: 查询接口不触发计算

查询接口 SHALL 只读快照中的 `hashes`，MUST NOT 为补齐缺失值在查询时下载安装包。

#### Scenario: 未开启计算的包
- **WHEN** 查询一个未开启计算的包
- **THEN** 响应 `hashes` 为 `null`，查询不产生任何下载

#### Scenario: 开启计算但本轮某架构缺失
- **WHEN** 查询一个开启计算、但本轮某架构计算失败的包
- **THEN** 响应沿用快照，缺失架构不出现，查询不触发补算

### Requirement: 开关是返回校验和的前提

系统 SHALL 以当前配置的 `compute_hashes` 决定是否返回快照中残留的 `hashes`，MUST NOT 在开关关闭后
继续返回历史值。`hashes` 与 `hashes_expected` SHALL 由同一次开关读取得出，不得出现「声称承诺却
不返回」或「返回了却声称不负责」的矛盾组合。

#### Scenario: 开关改回 false 而快照仍有旧值
- **WHEN** `packages.toml` 把某包的 `compute_hashes` 改回 false，而快照里仍是上一轮计算出的 `hashes`
- **THEN** 查询返回 `hashes: null`、`hashes_expected: false`，不返回过期校验和
