# Tasks

## 1. 算法与配置层

- [x] 1.1 `HashAlgorithmEnum` 增加 `B2 = "b2"`（`src/aur_auto_update/constants/package.py`）
- [x] 1.2 `_HASH_BUILDERS` 注册 `b2 -> hashlib.blake2b`（`src/aur_auto_update/utils/hash.py`）
- [x] 1.3 `Settings.hash_algorithm` 与 `PackageConfig.hash_algorithm` 字段，`get_effective_hash_algorithm()` 做覆盖合并（`src/aur_auto_update/config.py`）
- [x] 1.4 仓库根 `config.yaml` 的 `settings.hash_algorithm` 设为 `b2`

## 2. PKGBUILD 读写层

- [x] 2.1 `update_checksum()` 依据算法派生 `<algo>sums` / `<algo>sums_<arch>` 字段
- [x] 2.2 `get_checksum()` 接受 `hash_algorithm` 参数，默认与全局默认一致
- [x] 2.3 删除 SHA512 专用更新入口

## 3. 更新流程

- [x] 3.1 `PackageUpdater` 在单包入口解析一次生效算法并向下传递，子方法不再自行读取配置
- [x] 3.2 校验和计算、字段写入、既有值比对全部使用同一算法字符串

## 4. 测试

- [x] 4.1 `tests/test_hash.py` 覆盖 b2 计算与非法算法报错
- [x] 4.2 `tests/test_pkgbuild_editor.py` 覆盖 b2 字段读写与多算法共存
- [x] 4.3 `tests/test_package_updater_checksums.py` 覆盖包级覆盖与全局默认两条路径

## 5. 验证

- [x] 5.1 `uv run pytest`（`projects/aur-auto-update`）通过
- [x] 5.2 `uv run ruff check projects/` 与 `uv run ty check projects/` 通过

## 6. 收尾

- [x] 6.1 归档本变更前，确认主 spec 已随 `openspec archive` 生成到 `openspec/specs/checksum-algorithm/spec.md`
- [x] 6.2 删除已过期的历史设计文档 `docs/superpowers/specs/2026-06-01-b2-hash-support-design.md`（内容已并入本变更）
