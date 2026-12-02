# Proposal

## Why

仓库里的 VCS 包（`source` 为 `git+https://...`、校验和为 `SKIP`、`pkgver()` 从
commit 推导）无法被 `aur-auto-update` 更新：现有流程一律从 metadata API 取
「版本 + 下载产物 URL」，再下载安装包算校验和写回 PKGBUILD。VCS 包没有发布
产物，这条链路对它不成立，导致 `packages/vtype-linux-git` 只能靠人工盯上游。

若继续每加一个 git 包就单独写一次检查，维护成本随包数量线性增长；把它们统一
纳入 `config.yaml`，由现有每 4 小时的定时更新工作流驱动，才能让新增 VCS 包是
纯配置行为。

## What Changes

- `config.yaml` 的包配置新增可选 `vcs` 段，声明该包为 VCS 源：至少给出仓库 URL
  与版本比对方式
- 配置了 `vcs` 的包不再请求 metadata API，也不下载任何产物、不写校验和字段
- VCS 包的版本来源是远端仓库的最新提交；与 PKGBUILD 当前 `pkgver` 中记录的
  提交标识不一致时，更新 `pkgver` 并把 `pkgrel` 重置为 1
- VCS 包的 `source`、`sums` 字段不被改动（VCS 源的校验和约定为 `SKIP`）
- VCS 包若同时配置了 `github`，`vcs` 优先，`github` 被忽略（配置加载期报错拒绝，
  避免两套来源互相覆盖）
- 对既有包型（metadata 源、github 回退源）的行为保持不变；未配置 `vcs` 的包
  走原路径

## Capabilities

### New Capabilities

- `vcs-package-updates`: VCS 源的包如何声明、如何判定有新版本、以及更新时允许
  改动与禁止改动的 PKGBUILD 字段

### Modified Capabilities

（无。既有 `checksum-algorithm` 能力只描述非 VCS 包的字段派生，本变更不改变
其契约。）

## Impact

- `projects/aur-auto-update`：`config.py`（新增配置模型与互斥校验）、
  `services/`（新增 VCS 版本来源）、`services/package_updater.py`（分支到 VCS
  更新路径）
- 配置：仓库根 `config.yaml` 新增 `packages.vtype-linux-git.vcs`
- 下游：`packages/vtype-linux-git/PKGBUILD` 的 `pkgver` 由自动化改写，`pkgrel`
  随之重置；`source`/`b2sums` 不变
- CI：`update-packages.yml` 无需改动，改动后的 PKGBUILD 会被现有「PKGBUILD 已
  更新」分支检测到并推送 AUR
- 测试：`projects/aur-auto-update/tests/` 新增 VCS 版本来源单测；`config.yaml`
  配置解析用例
- 不涉及 `aur-metadata`：VCS 包无发布产物，元数据服务不采集此类包
