# Spec Delta

## ADDED Requirements

### Requirement: 校验和的来源

有效算法的校验和 SHALL 在版本前进路径优先取 metadata API 响应 `hashes` 中该架构该算法的值；
取不到时（包未开启计算、该架构计算失败，或响应只有其他算法）SHALL 下载安装包本地计算。
版本未变核对与版本降级验证 SHALL 始终本地下载，因为这两条路径要确认上游**当前**文件是否
被覆盖，服务端快照看不到采集之后的变化。两种来源算出的值写入 PKGBUILD 的字段名与格式一致，
均为该算法的小写十六进制。

#### Scenario: 版本前进且服务端提供了生效算法
- **WHEN** 版本高于当前 `pkgver`，且响应 `hashes` 中包含该包生效算法、该架构的值
- **THEN** 系统直接使用该值，不下载安装包

#### Scenario: 服务端未提供生效算法
- **WHEN** `hashes` 为 `null`、缺少该架构，或该架构只有其他算法
- **THEN** 系统下载该架构安装包并本地计算生效算法的校验和，再进行 PKGBUILD 改写

#### Scenario: 版本未变或版本降级
- **WHEN** 版本号与当前 `pkgver` 相同或更低
- **THEN** 系统下载各架构安装包核对上游当前文件，不使用 `hashes` 中的快照值

#### Scenario: 只剩部分架构需要本地计算
- **WHEN** 版本前进且部分架构有服务端值、其余缺失
- **THEN** 只为缺失的架构下载，本地计算与本地完整性校验行为与未接入服务端值时一致

### Requirement: 校验和与版本来源的一致性

系统 SHALL 只使用与当前版本来源同一次获取得到的校验和：metadata 响应中的 `hashes` 必须来自该响应
自身的快照；走 GitHub 本地回退时 MUST NOT 沿用 metadata 的 `hashes`，按本地下载计算。

#### Scenario: metadata 请求失败回退 GitHub
- **WHEN** metadata API 请求失败，包配置了 `github` 回退
- **THEN** 版本与 URL 取自 GitHub release，校验和由本地下载计算，不使用任何 metadata 残留值
