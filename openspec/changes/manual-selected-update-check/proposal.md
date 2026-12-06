# Proposal

## Why

目前只有两种触发路径：定时全量更新（每 4 小时），和手动 `Push to AUR`（推送现有 PKGBUILD）。
排查某个包、验证一个新上游版本时，维护者既不想等下一轮定时运行，也不想因为手动全量推送把
所有包一起提交到 AUR。仓库根目录的本地命令 `aur-auto-update -p <name>` 可以只更新指定包，
但 CI 上没有对应入口，本地运行又需要 aria2c 与可达的 metadata 服务。

## What Changes

- `Update Packages` 工作流的手动触发新增可选输入 `packages`：逗号或空格分隔的包名，可写
  `config.yaml` 配置键或 `packages/` 目录名；留空时保持现有「检查全部启用包」语义
- 更新前校验输入：未知包名、`enable: false` 或 PKGBUILD 缺失的包直接让运行失败并列出可用包名，
  不进入更新流程
- 指定包时，后续变更探测、`.SRCINFO`、提交都只作用于这些包；其余包即使有历史残留改动也不会被提交
- 手动检查只回写仓库并提交，不推送 AUR；发布仍由 `Push to AUR` 工作流负责
- 手动运行与定时运行共用并发组，且手动运行不取消进行中的定时运行

不新增独立工作流：更新、探测、`.SRCINFO`、提交、状态汇总的作业编排与定时路径完全一致，
仅入口参数不同，新开工作流会复制这五段逻辑，后续改一处要同步两处。

## Capabilities

### New Capabilities

- `manual-selected-update-check`: 手动按包检查更新的入口、包名解析与校验、失败隔离、回写范围与并发约束

### Modified Capabilities

- `partial-update-isolation`: 失败隔离与最终状态规则同样适用于手动指定包的运行

## Impact

- `.github/workflows/update-packages.yml`：新增一个手动输入、一个校验步骤，变更探测限定在选中包
- 不涉及 `aur-auto-update` CLI 参数与退出码、HTTP API、`config.yaml` 配置项与默认值、
  `packages/*/PKGBUILD`、镜像 tag
- 定时触发的行为不变（输入为空）
