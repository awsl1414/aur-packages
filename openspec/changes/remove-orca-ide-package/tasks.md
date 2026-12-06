# Tasks

## 1. 资产与配置

- [x] 1.1 删除 `packages/orca-ide/`（含本机构建产物）与 `structure/orca-ide.txt`
- [x] 1.2 `config.yaml`、`configs/packages.toml` 删除 `orca-ide` 条目，其子表一并移除
- [x] 1.3 删除 `openspec/changes/fix-orca-ide-desktop-launch/`

## 2. 测试

- [x] 2.1 删除 `tests/fixtures/orca_release_latest.json` 与 orca 专属用例
- [x] 2.2 `DEFAULT_PACKAGE_NAMES`、采集链路用例、字段绑定断言同步去掉 `orca-ide`
- [x] 2.3 `aur-auto-update` 的 GitHub 回退夹具改用现存包，不再引用 `stablyai/orca`

## 3. 文档与指令

- [x] 3.1 `structure/README.md`、`openspec/changes/add-offline-package-tests/tasks.md`、
      `manual-selected-update-check` 的示例与记录去掉 orca
- [x] 3.2 `.rulesync/rules/electron.md`、`.rulesync/skills/aur-package-onboarding/SKILL.md`、
      `docs/electron-packaging.md` 的示例改为现存包，并 `rulesync generate`

## 4. 验证

- [x] 4.1 全仓 `grep -ri orca` 只剩本变更目录
- [x] 4.2 两成员 pytest、`ruff check`、`ty check`、`openspec validate --all --strict` 通过
- [x] 4.3 `graphify update .` 重建知识图谱

验证记录：

- 2026-12-06 全仓 `git grep -i "orca\|stablyai"`（排除本变更目录）无命中；
  `packages/orca-ide/` 含未入库的 deb / pkg.tar.zst / src / pkg，共 1.3G，已随目录删除。
- `projects/aur-metadata` 295 passed（原 300，删除 4 个 orca 用例与 1 个参数化项）；
  `projects/aur-auto-update` 213 passed（用例改名并改用 solomd 夹具，数量不变）。
- `uv run --no-sync ruff check projects/`、`ty check projects/` 通过；
  `openspec validate --all --strict` 14 项通过。
- `rulesync generate --check` 通过；`PYTHONHASHSEED=0 graphify update .` 重建图谱。
- 已知残留：`GRAPH_REPORT.md` 的 Community 184 / 218 仍显示 `_orca_parser` / `orca-ide`
  旧标签，但其成员已与 orca 无关（humanizer CHANGELOG、agents-md 测试夹具）。这是 graphify
  按 community id 缓存标签的漂移，需重跑 LLM 标注才会更新，本次未处理。
