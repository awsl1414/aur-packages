# Spec Delta

## ADDED Requirements

### Requirement: 版本号唯一真相源

`aur-metadata` 的版本号 SHALL 只由 `projects/aur-metadata/pyproject.toml` 的
`version` 字段表示，且该字段 MUST 由发版 workflow 写入。

人工 MUST NOT 直接修改该字段来发版；`uv.lock` 中的成员版本 SHALL 与之一致。

#### Scenario: 人工手改版本号
- **WHEN** 有人直接改 `pyproject.toml` 的 `version` 并推送到 `dev`
- **THEN** 不产生正式版本发布：dev 推送只产出 `dev` 与 `dev-<短哈希>` 镜像，
  `latest` 不被移动

#### Scenario: 版本值与 lock 不一致
- **WHEN** 发版 workflow 写入新版本
- **THEN** 同一次提交中 `uv.lock` 的成员版本同步更新

### Requirement: 发版由 CI 递增版本

发版 SHALL 由手动触发的 workflow 执行，触发参数只能是递增类型
（`patch`/`minor`/`major`），MUST NOT 接受人工指定的具体版本号。

CI 计算出的新版本 SHALL 严格大于当前版本。

#### Scenario: 选择 patch 递增
- **WHEN** 当前版本为 `1.0.7`，触发发版并选择 `patch`
- **THEN** 新版本为 `1.0.8`

#### Scenario: 选择 minor 递增
- **WHEN** 当前版本为 `1.0.7`，触发发版并选择 `minor`
- **THEN** 新版本为 `1.1.0`

#### Scenario: 选择 major 递增
- **WHEN** 当前版本为 `1.0.7`，触发发版并选择 `major`
- **THEN** 新版本为 `2.0.0`

### Requirement: 已发布版本不可覆盖

发版 SHALL 在写入任何提交或 tag 之前检查目标版本是否已存在于镜像仓库；
已存在时 MUST 以失败终止，且不产生版本提交与 git tag。

#### Scenario: 目标版本已存在于 Docker Hub
- **WHEN** 递增得到的版本对应的镜像 tag 已存在
- **THEN** workflow 失败，`pyproject.toml`、`uv.lock` 与 git tag 均不被修改

### Requirement: 测试通过才发版

发版 SHALL 在递增版本之前运行 `aur-metadata` 的测试；测试失败时 MUST NOT
写入版本提交、git tag 或镜像。

#### Scenario: 测试失败
- **WHEN** 发版 workflow 中 `uv run pytest` 失败
- **THEN** 后续递增、提交、打 tag 与构建步骤全部不执行

### Requirement: 发版产出的标签集合

一次成功的发版 SHALL 产出：git tag `aur-metadata-v<版本>`、镜像 tag
`v<版本>`、`latest` 与 `dev`。

发版 MUST 前移 `dev`：生产部署固定拉取该标签，若发版不前移它，生产会长期停在
发布前的中间构建上。

推送 `dev` 的普通提交 SHALL 只产出镜像 tag `dev` 与 `dev-<短哈希>`，
MUST NOT 修改 `latest` 或任何 `v<版本>` 标签。

#### Scenario: 普通 dev 提交
- **WHEN** 有人向 `dev` 推送一提交改动了 `projects/aur-metadata/`
- **THEN** 构建出的镜像带 `dev` 与 `dev-<短哈希>`，`latest` 保持指向上次发版

#### Scenario: 成功发版
- **WHEN** 发版 workflow 完整通过
- **THEN** `latest`、`dev` 与 `v<新版本>` 均指向本次构建，且仓库中存在同名 git tag
