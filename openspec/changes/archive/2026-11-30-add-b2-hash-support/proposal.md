# Proposal

## Why

`zen-browser-twilight-bin` 的 PKGBUILD 使用 `b2sums`（BLAKE2b），而自动更新工具早期把校验和算法硬编码为 SHA512，导致该包的校验和字段始终无法被正确写入。此变更把算法变成可配置项，并让「全局默认 + 包级覆盖」成为一条稳定的对外契约。

## What Changes

- 哈希算法从硬编码改为配置驱动：`settings.hash_algorithm` 提供全局默认，包级 `hash_algorithm` 可覆盖
- 支持的算法集合固定为 `b2`（BLAKE2b-512）、`sha512`、`sha256`；未知算法在计算时以错误拒绝，不静默回退
- `PKGBUILD` 中写入/读取的校验和字段名随算法派生（`<algo>sums`、`<algo>sums_<arch>`）
- 工具内不再存在 SHA512 专用的更新入口
- **BREAKING**（对配置）：`config.yaml` 中 `settings.hash_algorithm` 的默认值由 `sha512` 改为 `b2`，未显式声明算法的包在升级后写入 `b2sums`

## Capabilities

### New Capabilities

- `checksum-algorithm`: 校验和算法的选择规则（全局默认、包级覆盖、支持的算法集合），以及校验和字段名的派生方式

### Modified Capabilities

（无。本变更只建立新的能力契约，未修改既有能力的对外行为。）

## Impact

- `projects/aur-auto-update`：`constants/package.py`、`utils/hash.py`、`config.py`、`pkgbuild_editor.py`、`services/package_updater.py`
- 配置：仓库根 `config.yaml` 的 `settings.hash_algorithm`
- 下游：`packages/*/PKGBUILD` 的校验和字段种类由配置决定，`namcap`/`makepkg` 校验随之变化
- 测试：`projects/aur-auto-update/tests/` 中哈希与 PKGBUILD 编辑相关用例
