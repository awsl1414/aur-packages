# Proposal

## Why

`aur-metadata` 的工作流只查询 Docker Hub，并把无法确认的 HTTP 响应当作版本未发布，可能覆盖已发镜像。同一次运行向两个仓库写入时也可能只成功一侧，重跑需要能补齐缺失标签而不重建镜像。

## What Changes

- **BREAKING（维护者发版流程）**：推送 `dev` 或按默认选项手动运行只更新开发标签。正式发版改为在包含新工作流的 `main` 或与目标版本匹配的发布分支上，手动选择 `release`。原有镜像名称、标签名称和拉取方式不变。
- Docker Hub 与 GHCR 均须核验正式版本标签。只补发已确认缺失的一侧；已有版本摘要不一致或探测结果不明确时停止。
- 正式产物在 `linux/amd64`、`linux/arm64` 上通过容器冒烟、两侧正式版本标签核对一致后，才允许推进 `latest`。重跑不得使 `latest` 回退。
- 按锁文件安装测试依赖；发布结果记录实际源码提交、镜像索引摘要和两侧状态。

## Capabilities

### New Capabilities

- `metadata-image-publishing`：定义 `aur-metadata` 开发构建、双仓库正式发布、补发和 `latest` 提升的契约。

### Modified Capabilities

无。

## Impact

影响 `aur-metadata` 的 GitHub Actions 发布工作流、发布维护工具及维护者文档。不改变 HTTP API、镜像名称和标签约定，不涉及 `packages/*/PKGBUILD`、`config.yaml` 或 sheng 部署。
