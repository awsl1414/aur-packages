# Spec Delta

## ADDED Requirements

### Requirement: 校验和的来源

有效算法的校验和 SHALL 优先取 metadata API 响应 `hashes` 中该架构该算法的值；只要该值存在就必须
无条件采用，不下载安装包复核，对版本前进、版本未变、版本降级三条路径一致。取不到时（包未开启计算、
该架构计算失败，或响应只有其他算法）SHALL 下载安装包本地计算。两种来源算出的值写入 PKGBUILD 的
字段名与格式一致，均为该算法的小写十六进制。

#### Scenario: 版本前进且服务端提供了生效算法
- **WHEN** 版本高于当前 `pkgver`，且响应 `hashes` 中包含该包生效算法、该架构的值
- **THEN** 系统直接使用该值，不下载安装包

#### Scenario: 版本未变且服务端提供了生效算法
- **WHEN** 版本号与当前 `pkgver` 相同，且响应 `hashes` 中有生效算法的值
- **THEN** 系统直接使用该值，与该架构当前校验和比较后决定是否自增 `pkgrel`，不下载安装包

#### Scenario: 版本降级且服务端提供了生效算法
- **WHEN** 版本号低于当前 `pkgver`，且响应 `hashes` 中有生效算法的值
- **THEN** 系统直接使用该值判定上游文件是否变化，不下载安装包，也不改写 PKGBUILD

#### Scenario: 服务端未提供生效算法
- **WHEN** `hashes` 为 `null`、缺少该架构，或该架构只有其他算法
- **THEN** 系统下载该架构安装包并本地计算生效算法的校验和，再进行对应路径的 PKGBUILD 处理

#### Scenario: 只剩部分架构需要本地计算
- **WHEN** 部分架构有服务端值、其余缺失
- **THEN** 只为缺失的架构下载，本地计算与本地完整性校验行为与未接入服务端值时一致

### Requirement: 回退下载的来源可见

系统 SHALL 依据响应的 `hashes_expected` 区分本轮回退的性质：为 `true` 表示该包应由 metadata 提供
校验和，此轮回退属异常，SHALL 记 WARNING 指明哪些架构缺失；为 `false` 或字段缺失（旧版服务端）
表示按设计由本地计算，属正常路径，不告警。两种情形下回退的判定与失败语义一致。

#### Scenario: 服务端应提供却缺失
- **WHEN** `hashes_expected` 为 `true`，但响应 `hashes` 缺少某架构的生效算法
- **THEN** 系统本地下载计算该架构校验和，并记 WARNING 说明服务端校验和缺失及缺失的架构

#### Scenario: 按设计本地计算
- **WHEN** `hashes_expected` 为 `false`，或响应不含该字段
- **THEN** 系统本地下载计算，不产生告警

#### Scenario: 承诺提供却连回退入口都没有
- **WHEN** `hashes_expected` 为 `true`，且该架构既无服务端值、也无任何可下载 URL
- **THEN** 按既有失败语义处理：写路径整体放弃更新，仅验证路径记为无法验证；
  MUST NOT 跳过该架构的校验继续写盘

### Requirement: 校验和与版本来源的一致性

系统 SHALL 只使用与当前版本来源同一次获取得到的校验和：metadata 响应中的 `hashes` 必须来自该响应
自身的快照；走 GitHub 本地回退时 MUST NOT 沿用 metadata 的 `hashes`，按本地下载计算。

#### Scenario: metadata 请求失败回退 GitHub
- **WHEN** metadata API 请求失败，包配置了 `github` 回退
- **THEN** 版本与 URL 取自 GitHub release，校验和由本地下载计算，不使用任何 metadata 残留值
