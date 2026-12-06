# Tasks

## 1. 配置

- [x] 1.1 `configs/packages.toml` 为 `qq`、`trae`、`trae-cn`、`zcode` 加 `compute_hashes = true`

## 2. 测试

- [x] 2.1 `test_packages_config` 断言开启开关的包集合恰为这四个
- [x] 2.2 `test_collect_pipeline` 按真实配置采集并断言 `package_versions.hashes` 落库

## 3. 验证与部署

- [x] 3.1 两成员 pytest、`ruff check`、`ty check`、`openspec validate --all --strict` 通过
- [ ] 3.2 部署到 sheng：删除旧库 → 拉取新 dev 镜像 → 启动，确认响应 `hashes` 与本地计算一致
- [ ] 3.3 确认 GitHub Actions 一次更新运行不再为这四个包下载安装包

验证记录：

- 2026-12-06 本机 `uv run --no-sync pytest`：aur-metadata 299 passed（原 295，新增 4 个参数化用例）；
  `ruff check projects/`、`ty check projects/` 均通过。
- 3.2 待执行。部署库当前 schema 没有 `compute_hashes` / `hashes` 列（`pragma table_info` 命中 0），
  必须删 `data/aur_packages.db` 后由启动流程重建，否则新镜像读不到列直接报错。
