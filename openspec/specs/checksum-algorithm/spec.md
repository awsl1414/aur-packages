# checksum-algorithm Specification

## Purpose

规定自动更新工具为 PKGBUILD 写入与读取校验和时如何选择哈希算法，以及对应的字段命名，使包维护者可以通过配置而非改代码切换算法。

## Requirements

### Requirement: 支持的哈希算法集合

系统 SHALL 支持 `b2`（BLAKE2b-512）、`sha512`、`sha256` 三种哈希算法，算法标识不区分大小写。

#### Scenario: 使用受支持的算法
- **WHEN** 配置指定 `b2`、`sha512` 或 `sha256`（任意大小写）
- **THEN** 系统使用对应算法计算安装包校验和，并以小写十六进制输出

#### Scenario: 指定未知算法
- **WHEN** 配置指定了集合之外的算法名
- **THEN** 系统以错误终止该包的处理，并在错误信息中列出受支持的算法集合

#### Scenario: 安装包文件缺失
- **WHEN** 待计算校验和的文件不存在
- **THEN** 系统报错终止，且不写入任何校验和字段

### Requirement: 算法的选择优先级

有效算法 SHALL 按「包级配置 > 全局默认」解析，包级未配置时使用全局默认。

#### Scenario: 包级覆盖全局默认
- **WHEN** 全局默认是 `b2`，某包显式配置 `hash_algorithm = sha512`
- **THEN** 该包写入 `sha512sums`，其余包仍写入 `b2sums`

#### Scenario: 包级未配置
- **WHEN** 某包未声明 `hash_algorithm`
- **THEN** 该包使用全局默认算法

### Requirement: 校验和字段名派生

写入与读取的 PKGBUILD 字段名 SHALL 由有效算法派生：架构特定包使用 `<algo>sums_<arch>`，`arch=('any')` 包使用 `<algo>sums`。

#### Scenario: 架构特定包更新校验和
- **WHEN** 有效算法为 `b2` 且包声明了单一架构 `x86_64`
- **THEN** 系统更新 `b2sums_x86_64`，不改动其它算法的 sums 字段

#### Scenario: 读取既有校验和
- **WHEN** 校验和文件按有效算法读取 `b2sums_<arch>`
- **THEN** 系统返回该字段当前值；字段不存在时返回空值而非报错
