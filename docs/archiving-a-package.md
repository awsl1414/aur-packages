# 归档软件包

本文档是归档软件包流程的唯一来源，与 [添加新软件包](adding-a-package.md) 对称。

## 先区分「暂停」与「归档」

| 状态 | 适用场景 | 处理方式 |
| ---- | -------- | -------- |
| **暂停（Paused）** | 上游临时故障、解析规则待修、短期不跟进 | 保留在 `packages/<pkg>/`，`config.yaml` 设 `enable: false` 并注释原因与日期 |
| **归档（Archived）** | 上游停更、转闭源、已有替代品、决定不再维护 | 走下方完整归档流程 |

## 目录约定

- 归档目录位于仓库根 `archived/<pkg>/`。
- **不要把归档目录放进 `packages/` 内**（例如 `packages/_archived/`）：`.github/workflows/push-to-aur.yml` 无参触发时会直接遍历 `packages/*/`，不读取 `config.yaml` 的 `enable`，会把子目录误判成待推送包。
- 归档台账统一维护在 [`archived/README.md`](../archived/README.md)。

## 归档步骤

### 第 1 步：移动包资产并登记台账

使用 `git mv` 移出 `packages/` 以保留完整提交历史，不要改动归档目录内的 `PKGBUILD` 与本地源文件（保留归档时刻的快照）：

```bash
git mv packages/<pkg> archived/<pkg>
```

在 [`archived/README.md`](../archived/README.md) 中新增一行，记录：包名、最后版本、归档日期、归档原因、替代包（如有）、metadata 包名、AUR 远端状态。

### 第 2 步：移除活跃更新配置

从仓库根 [`config.yaml`](../config.yaml) 删除对应包条目，避免留下指向不存在 `PKGBUILD` 的悬空配置。

### 第 3 步：移除元数据采集配置

1. 从 [`projects/aur-metadata/configs/packages.toml`](../projects/aur-metadata/configs/packages.toml) 删除对应的 `[[packages]]` 段及其子表。
2. 同步更新 [`projects/aur-metadata/tests/fakes.py`](../projects/aur-metadata/tests/fakes.py) 中的 `DEFAULT_PACKAGE_NAMES`，以及依赖真实 `packages.toml` 的测试（如 `projects/aur-metadata/tests/test_packages_config.py`、`projects/aur-metadata/tests/test_collect_pipeline.py`）。
3. **代码边界**：归档只处理配置与资产，不强制顺手删除专属 parser、配置项或测试夹具；若要彻底下线专属代码，单独作为重构提交处理。
4. **线上数据库迁移与清理**：服务启动时会自动执行配置迁移（`config_migrator.migrate_packages_config`），将已从 `packages.toml` 移除的孤儿包自动软禁用（`enabled = 0`，保留 `package_versions` 历史快照）。也可手动执行 CLI 子命令：

```bash
# 预览迁移与清理计划（不写库）
uv run --package aur-metadata aur-metadata migrate --dry-run

# 执行同步与软禁用（保留历史）
uv run --package aur-metadata aur-metadata migrate

# 确认不再保留历史时，硬删除孤儿包（ON DELETE CASCADE）
uv run --package aur-metadata aur-metadata migrate --prune
```

若不重启服务且仅需在线停采，也可调用 `POST /api/v1/packages/reload`（先在 DB 或通过 `migrate` 设为 `enabled = 0`）。

### 第 4 步：清理文档与示例引用

搜索仓库内对 `packages/<pkg>` 的引用：

```bash
rg -n "<pkg>" --glob '!uv.lock' --glob '!graphify-out/**' --glob '!openspec/changes/archive/**'
```

- 指向 `packages/<pkg>/` 的相对链接改为 `archived/<pkg>/` 并注明已归档。
- 示例命令（如 `README.md`、`.rulesync/rules/overview.md`）改用仍在维护的活跃包。
- 若修改了 `.rulesync/rules/`，运行 `rulesync generate` 同步生成产物。
- `openspec/changes/` 等历史记录保持原样，不回改历史提案。

### 第 5 步：处理 AUR 远端（人工）

视情况在 AUR 网页上执行：

- **Disown（孤儿化）**：包仍有价值，让出给社区接手；
- **Merge / Deletion request**：已被替代或上游永久失效。

处理后回到 [`archived/README.md`](../archived/README.md) 更新 `AUR 状态` 列。

## 验证

```bash
# 确认 updater 不再列出该包
uv run --frozen --package aur-auto-update aur-auto-update --list

# 若改动了 packages.toml，运行 aur-metadata 测试
(cd projects/aur-metadata && uv run --frozen pytest)

# 若改动了 .rulesync/rules/，校验生成文件一致性
rulesync generate --check
```

## 恢复归档包

归档可逆：按反向步骤执行 `git mv archived/<pkg> packages/<pkg>`，补回 `config.yaml` 与 `packages.toml` 条目、更新测试集合，并在 DB 将 `enabled` 设回 `1` 后 reload。
