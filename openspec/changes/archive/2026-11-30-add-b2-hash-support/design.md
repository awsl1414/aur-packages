# Design

## Context

参见 proposal.md 的 Why。当前实现已落在 `projects/aur-auto-update`：

- 算法枚举在 `constants/package.py`（`HashAlgorithmEnum`），构建器表在 `utils/hash.py`（`_HASH_BUILDERS`），两者都是「字典 + 字符串键」结构，扩展算法只需加一行
- `config.py` 中 `Settings.hash_algorithm` 为全局默认，`PackageConfig.hash_algorithm` 允许包级覆盖，由 `get_effective_hash_algorithm()` 合并
- `pkgbuild_editor.py` 的 `update_checksum()` / `get_checksum()` 接受算法名并派生 `<algo>sums_<arch>` 字段
- 配置文件的相对路径以配置文件所在目录为基准解析，旧文档写作 `scripts/` 的路径均已迁移到 `projects/aur-auto-update/`

## Goals / Non-Goals

**Goals:**

- 算法选择完全由配置驱动，代码路径与算法无关
- 新增算法时只改 `HashAlgorithmEnum` 与 `_HASH_BUILDERS` 两处

**Non-Goals:**

- 不改动 `packages/` 下任何 PKGBUILD 的既有算法
- 不改动解析器（parsers）与下载（fetcher）逻辑
- 不引入多算法并行校验，也不保留 SHA512 专用更新入口

## Decisions

**用配置而非 per-package 代码分支。** 备选方案是给 `zen-browser-twilight-bin` 加特判，会让算法概念渗透进更新流程，新增第二个 b2 包时还要再改一次。配置合并只在一处（`get_effective_hash_algorithm`），流程其他部分只见到一个字符串。

**算法名不区分大小写，输出统一为小写十六进制。** `config.yaml` 与 PKGBUILD 字段名共享同一份字符串，统一小写后可以避免 `B2sums_x86_64` 这类无效字段。

**未知算法在计算点报错，不回退默认。** 静默回退会让 PKGBUILD 写入错误算法族的 sums 字段，而 makepkg 只会报「校验和缺失」，排查成本远高于直接报错。

## Risks / Trade-offs

- 全局默认改为 `b2` 会让既有 sha512 包在首次更新时切换到 `b2sums`，PKGBUILD 中旧的 `sha512sums` 残留 → 文档与 `config.yaml` 注释显式说明；残留字段可由 `namcap` 发现
- BLAKE2b-512 与 SHA512 等长（128 hex），容易混淆 → 以字段名前缀区分，测试断言长度
- 校验和由本地下载后计算，算法选择错误不影响 metadata 服务 → 回滚只需改回配置，不涉及数据迁移

## Migration Plan

已实施完成。对外只体现为默认值变化：需要维持 sha512 的包在 `config.yaml` 中显式声明 `hash_algorithm: sha512`；回滚则恢复全局默认。无数据迁移。
