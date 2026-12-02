# Proposal

## Why

`aur-metadata` 的镜像发布缺少单一版本来源，实际已产生不一致：仓库
`pyproject.toml` 是 `1.0.5`，Docker Hub 上 `latest` 与 `v1.0.6` 指向已发布的
1.0.6，而 1.0.6 的发布提交躺在一个未合并的 `release/aur-metadata-v1.0.6`
分支上。

根因是版本号由人手工写入 `pyproject.toml`，CI 只能「读它、查 Docker 上有没有
这个 tag」——无法判断该版本号是否应该存在。于是：

- 同一个人可以在两个分支上写出互相矛盾的版本
- 忘记改版本号时，CI 静默降级为推 `dev` 标签，正式版本被跳过且无报错
- 忘记 `uv lock` 时，镜像里的 `importlib.metadata` 版本与 `pyproject.toml` 不符

## What Changes

- 新增 `release-metadata.yml`：人工只能选择 `patch`/`minor`/`major`，不能指定
  具体版本号；CI 读当前版本、递增、写回 `pyproject.toml`、`uv lock`、提交到
  `dev`、打 git tag `aur-metadata-v<版本>`、构建并推送 `v<版本>` 与 `latest`
- 发版前 CI 检查目标版本在 Docker Hub 与 GHCR 是否已存在，存在即失败，不覆盖
  已发布的 tag
- `publish-metadata-image.yml` 收窄为只产出 `dev` 与 `dev-<短哈希>`：推 `dev`
  的普通提交不再可能移动 `latest`
- 发版前提是 `aur-metadata` 测试通过；测试失败不产生版本提交与 tag
- `pyproject.toml` 的 `version` 明确为唯一真相源，且标注为 CI 写入、人工不可改

## Capabilities

### New Capabilities

- `metadata-release`: `aur-metadata` 镜像的版本来源、发版触发方式、tag 生成规则，
  以及 dev 镜像与正式版本的职责划分

### Modified Capabilities

（无。既有能力不涉及发布流程。）

## Impact

- `.github/workflows/`：新增 `release-metadata.yml`，修改 `publish-metadata-image.yml`
- `projects/aur-metadata/pyproject.toml`：`version` 当前值升到 `1.0.7`，注释改为
  说明它由 CI 写入
- `uv.lock`：同步成员版本
- `projects/aur-metadata/README.md`：重写「使用已发布镜像」与发版流程说明
- 对外契约：镜像 tag 集合不变（`v<版本>`、`latest`、`dev`、`dev-<sha>`），但
  `latest` 只能由发版 workflow 移动，普通 dev 提交不再影响它
- 不影响 HTTP API、`config.yaml`/`configs/*.toml`、CLI 参数与退出码
