# Spec Delta

## ADDED Requirements

### Requirement: 新增包的采集链路离线验证

仓库 SHALL 对 `projects/aur-metadata/configs/packages.toml` 中登记的每一个包，用
离线夹具验证「包定义 → 解析器 → 采集落库」全链路，不发出真实网络请求。

夹具 MUST 取自真实上游响应；无法获取的环节 MAY 用结构等价的桩，并说明原因。
验证 MUST 从真实 `packages.toml` 读取包定义，不得在测试中另抄一份规则。

#### Scenario: 已登记包全部有离线用例
- **WHEN** 运行 `aur-metadata` 测试
- **THEN** `packages.toml` 中的每个包都有对应的离线采集用例

#### Scenario: 新增包漏补夹具
- **WHEN** `packages.toml` 新增一个包，但离线用例的包清单未同步
- **THEN** 一致性测试失败，并列出缺少用例的包名

#### Scenario: 采集结果与配置一致
- **WHEN** 用真实上游响应夹具采集某包
- **THEN** 落库的版本号与各架构 URL 与 `packages.toml` 规则应产出的值一致

### Requirement: 非 VCS 包的更新链路离线验证

仓库 SHALL 对非 VCS 包验证从版本来源到 PKGBUILD 改写的完整更新流程，只桩掉外部
副作用（metadata 请求、外部下载器），校验和 MUST 由真实计算路径得出。

验证输入可以是固定的最小 PKGBUILD，不要求取自仓库当前 `packages/*/PKGBUILD`；
包与真实配置的一致性由采集链路那条 Requirement 负责。

#### Scenario: 版本升级改写 PKGBUILD
- **WHEN** 版本来源给出的版本高于 PKGBUILD 当前 `pkgver`
- **THEN** `pkgver` 被改写、`pkgrel` 重置为 1（不沿用旧值）、架构特定的 `source`
  与校验和字段更新为新值，本地源条目与别名条目保持原样

#### Scenario: 版本未变而内容变化
- **WHEN** 版本来源给出的版本与当前 `pkgver` 相同，但下载内容校验和与 PKGBUILD
  记录的不同
- **THEN** `pkgrel` 在原值上递增，`pkgver` 与 `source` 不变，校验和字段写入新值

#### Scenario: 失败不改坏 PKGBUILD
- **WHEN** 版本来源失败、下载失败或 PKGBUILD 不存在
- **THEN** 该包记为失败，PKGBUILD 内容逐字节不变
