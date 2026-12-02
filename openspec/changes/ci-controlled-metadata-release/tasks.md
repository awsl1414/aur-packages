# 任务

## 1. 工作流

- [x] 1.1 新增 `.github/workflows/release-metadata.yml`：`workflow_dispatch` 输入
  只有 `bump`（patch/minor/major）；job 依次为 test → bump → build → notice
- [x] 1.2 `bump` job 读当前版本、按类型递增、写回 `pyproject.toml`、`uv lock`、
  提交到 `dev`、打 tag `aur-metadata-v<版本>` 并推送
- [x] 1.3 `bump` job 在写入前检查 Docker Hub 与 GHCR 上目标 tag 是否存在，存在即失败
- [x] 1.4 `build` job 只产出 `v<版本>` 与 `latest`
- [x] 1.5 `publish-metadata-image.yml` 收窄：去掉版本号读取与「是否已发布」判断，
  tag 固定为 `dev` 与 `dev-<短哈希>`

## 2. 版本与配置

- [x] 2.1 `projects/aur-metadata/pyproject.toml` 的 `version` 升到 `1.0.7`
- [x] 2.2 更新该文件的版本注释：说明它是唯一真相源、由 CI 写入、人工不可改
- [x] 2.3 `uv lock` 同步 `uv.lock` 中的成员版本

## 3. 文档

- [x] 3.1 `projects/aur-metadata/README.md` 重写镜像标签与发版流程说明，
  明确两个 workflow 的分工与「唯一真相源」

## 4. 验证

- [x] 4.1 两个 workflow 文件通过 YAML 解析
- [x] 4.2 递增算术本地验证：`1.0.7` 的 patch/minor/major 分别得到 `1.0.8` / `1.1.0` / `2.0.0`
- [x] 4.3 确认 `v1.0.7` 在 Docker Hub 上不存在（404），`v1.0.6` 存在（200）
- [x] 4.4 `cd projects/aur-metadata && uv run pytest`：247 passed
- [x] 4.5 `uv run ruff check projects/` 与 `uv run ty check projects/` 通过
- [x] 4.6 `openspec validate --all --strict` 通过
