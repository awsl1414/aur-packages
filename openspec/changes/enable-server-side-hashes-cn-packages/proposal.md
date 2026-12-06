# Proposal

## Why

`compute_hashes` 已在 `metadata-side-checksums` 里实现并通过测试，但线上没有一个包开启，能力处于
未验证状态。`qq`、`trae`、`trae-cn`、`zcode` 的安装包都在国内 CDN，GitHub Actions 在境外下载这些
文件慢且易中断，一轮更新常被下载拖长；部署在国内的 `aur-metadata` 拉同一文件要快得多。

## What Changes

- `configs/packages.toml`：`qq`、`trae`、`trae-cn`、`zcode` 四个包加 `compute_hashes = true`
- 测试：`test_packages_config` 断言开启该开关的包集合恰为这四个（漏改与误开都要失败）；
  `test_collect_pipeline` 补一条按真实配置驱动、断言校验和落库的用例
- 部署：sheng 上的 `aur-metadata` 换用新镜像。该镜像首次带 `compute_hashes` / `hashes` 列，
  按既有约定删除 `data/aur_packages.db` 后重启建库（采集结果由定时任务再生）

## Capabilities

### New Capabilities

无。

### Modified Capabilities

无。开关语义、`hashes` 字段形状与降级规则已由 `metadata-side-checksums` 定义，本次只改取值。

## Impact

- HTTP API 无变化：`hashes` 本就为可选字段，这四个包从 `null` 变为有值
- `aur-auto-update` 版本前进时改为优先取服务端校验和，不再为这四个包下载安装包；算法选择与
  缺失回退逻辑不变
- 服务端每轮采集（4 小时）会下载这四个包的安装包，`trae` / `trae-cn` 各两架构、`qq` 三架构；
  磁盘与带宽消耗随之上来，上游文件很大时需相应调长采集周期
- sheng 上的历史采集记录随删库清空，不影响其他包的功能
