# Proposal

## Why

`orca-ide` 不再维护：AUR 侧的删除申请已由维护者提交。仓库继续保留 `packages/orca-ide/`、采集定义、
更新配置和测试夹具，会让 CI 继续为已下架包检查更新并在有新版本时推送，等于维护一个不存在的 AUR 包。

## What Changes

- 删除 `packages/orca-ide/`（`PKGBUILD`、`.SRCINFO`、`README.md`、`LICENSE`）
- `config.yaml` 删除 `orca-ide` 条目；`configs/packages.toml` 删除对应 `[[packages]]` 及其子表
- 删除离线测试中 orca 专属的夹具与用例：`tests/fixtures/orca_release_latest.json`、
  `test_rule_parser.py` 的 Orca 规则用例、`test_collect_pipeline.py` 的 orca 项、
  `test_packages_config.py` 的字段绑定断言、`fakes.py` 的包名集合
- `aur-auto-update` 的 GitHub 回退测试改用 `solomd` 作为 deb 后缀匹配样本，不再引用已删除的上游仓库
- 删除已完成的变更目录 `openspec/changes/fix-orca-ide-desktop-launch/`
- 删除 `structure/orca-ide.txt` 与 `structure/README.md` 中的列举
- 文档与指令中只作为示例出现的 `Orca` 替换为现存包（`ZCode`、`QQ`）

## Capabilities

### New Capabilities

无。

### Modified Capabilities

无。删除一个包的打包资产与采集配置不改变任何既有能力的行为契约；仍在维护的包不受影响。

## Impact

- 不触及 HTTP API、CLI 参数与退出码，对其他包无行为变化
- 已安装 `orca-ide` 的用户不受影响：AUR 上的删除由 AUR 侧完成，本地包继续可用
- 部署中的 `aur-metadata` 会在下次启动时报告 `orca-ide` 为 orphan 并保留该行；需要停掉它的采集可在
  数据库把 `enabled` 置 false 或手动删行（采集结果可由定时任务再生）
- 删除 `packages/orca-ide/` 中的本机构建产物（deb、pkg.tar.zst、`src/`、`pkg/`）不进 git，随目录一并清理
