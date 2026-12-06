# Tasks

## 1. 配置

- [x] 1.1 `configs/packages.toml` 为 `qq`、`trae`、`trae-cn`、`zcode` 加 `compute_hashes = true`

## 2. 测试

- [x] 2.1 `test_packages_config` 断言开启开关的包集合恰为这四个
- [x] 2.2 `test_collect_pipeline` 按真实配置采集并断言 `package_versions.hashes` 落库

## 3. 验证与部署

- [x] 3.1 两成员 pytest、`ruff check`、`ty check`、`openspec validate --all --strict` 通过
- [x] 3.2 部署到 sheng：删除旧库 → 拉取新 dev 镜像 → 启动，确认响应 `hashes` 与本地计算一致
- [ ] 3.3 确认 GitHub Actions 一次更新运行不再为这四个包下载安装包

验证记录：

- 2026-12-06 本机 `uv run --no-sync pytest`：aur-metadata 299 passed（原 295，新增 4 个参数化用例）；
  `ruff check projects/`、`ty check projects/` 均通过。
- 2026-12-06 部署：旧库备份到 `backup/aur_packages.db` 后删除（宿主属主 `app`，用容器内 root 删）。
  新镜像首启执行 schema.sql 建库，`packages.compute_hashes` 与 `package_versions.hashes` 两列就位；
  seeder 报告「更新 4 个 `qq`/`trae`/`trae-cn`/`zcode`」，其余 10 个包无变化。
- 首轮采集后四个包的 `hashes` 均落库，经 `https://aur.llz.asia/api/v1/packages/<name>` 可见，
  各架构都有 `b2`/`sha512`/`sha256`。
- 部署配置清掉了三个已失效的键：`max_concurrent_downloads`、`version_stale_seconds`、
  `misfire_grace_seconds`（代码侧早已不再读取）。
- 3.3 待下一轮定时更新运行后核对。

