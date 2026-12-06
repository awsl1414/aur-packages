# Proposal

## Why

定时更新工作流只凭 `aur-auto-update` 的退出码决定是否继续：任一包失败即退出码 `1`，之后的变更探测、`.SRCINFO` 生成、提交与 AUR 推送全部被跳过。上游单个包失效（如 release 仓库 404）就会让其余十几个包的更新一直堆积，要等人工排除故障后才恢复发布。

## What Changes

- `aur-auto-update` 新增可选参数 `--summary-file <path>`，把本轮结果写成 JSON；退出码语义不变
- 定时更新工作流按包隔离失败：失败包被排除出推送集合，其余有变更的包照常生成 `.SRCINFO`、提交并推送 AUR
- `.SRCINFO` 生成改为逐包判定：只有成功生成 `.SRCINFO` 的包才提交与推送，PKGBUILD 与 `.SRCINFO` 取自同一次更新
- 工作流末尾新增状态汇总作业：有包失败或任一作业失败时，整个运行显示为失败并列出失败包
- 手动全量推送工作流采用同样的 `.SRCINFO` 逐包隔离与状态汇总
- 更新未跑完（依赖、配置、进程崩溃）时不产出汇总文件，工作流整体中止，不推送任何包

## Capabilities

### New Capabilities

- `partial-update-isolation`: 包更新失败隔离的边界、汇总文件契约与工作流最终状态的判定规则

### Modified Capabilities

无。

## Impact

- `aur-auto-update` CLI 新增可选参数 `--summary-file`，属增量变更，**非 BREAKING**：不传时行为、输出与退出码不变
- `.github/workflows/update-packages.yml` 与 `push-to-aur.yml` 的作业编排
- 不涉及 HTTP API、配置文件项与默认值、`packages/*/PKGBUILD`、`config.yaml` 结构与镜像 tag
