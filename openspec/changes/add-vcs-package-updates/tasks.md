# 任务

## 1. 配置层

- [x] 1.1 `projects/aur-auto-update/src/aur_auto_update/config.py` 新增 `VcsSourceConfig`：
  `repo`（必填，须为非空字符串）、`ref`（默认 `HEAD`）、`short_sha_length`
  （默认 7，校验 4..40 的整数）
- [x] 1.2 `PackageConfig` 增加 `vcs: VcsSourceConfig | None = None`
- [x] 1.3 `PackageConfig` 增加互斥校验：`vcs` 与 `github` 同时存在时构造失败，
  错误信息点名该包并说明两者互斥
- [x] 1.4 `config.yaml` 为 `vtype-linux-git` 增加 `vcs` 段（`repo` 为
  `https://github.com/zhl-HFUT/vtype-linux.git`）

## 2. 读写层

- [x] 2.1 `pkgbuild_editor.py` 增加短 SHA 提取辅助：从 `pkgver` 末段取出
  `<short_sha_length>` 位十六进制标识，取不到返回 `None`
- [x] 2.2 `pkgbuild_editor.py` 增加版本构造辅助：保留旧 `pkgver` 中短 SHA 之前的
  前缀，拼接新短 SHA；旧版本无可识别前缀时用 `r<epoch-second>.<sha>`

## 3. 流程

- [x] 3.1 新增 `services/vcs_version_service.py`：`VcsVersionService.probe(repo, ref)`
  调用 `git ls-remote`，返回远端 HEAD 的短 SHA；命令失败、输出为空或格式不符时
  抛错（消息含仓库与 ref）
- [x] 3.2 `services/package_version_provider.py` 不承担 VCS：VCS 路径独立于
  `ParsedPackage`（后者语义是「版本 + 下载 URL」，VCS 包没有 URL）
- [x] 3.3 `services/package_updater.py` 在 `update_package` 开头分支到
  `_update_vcs_package`；该方法只用 editor 读写 `pkgver`/`pkgrel`，不触碰
  `source` 与 `sums`
- [x] 3.4 VCS 包判定为最新时返回成功且不写文件；判定有新版本时 `pkgrel` 重置为 1

## 4. 测试

- [x] 4.1 `tests/test_config.py`：`vcs` 默认值与 `short_sha_length` 边界；
  `vcs` + `github` 互斥报错
- [x] 4.2 `tests/test_pkgbuild_editor.py`：短 SHA 提取覆盖 `r120.c1cb167`、
  `20261202.c1cb167`、无 SHA 的 `1.2.3` 三种形态；版本构造保持前缀
- [x] 4.3 `tests/test_vcs_version_service.py`：`git ls-remote` 输出解析、
  空输出、命令失败三种情况（用桩替换 subprocess）
- [x] 4.4 VCS 更新路径的端到端单测：版本相同不写文件、版本不同只改 `pkgver` 与
  `pkgrel`、`source`/`sums` 不被改写

## 5. 验证

- [x] 5.1 `cd projects/aur-auto-update && uv run pytest` 全绿
- [x] 5.2 `uv run ruff check projects/` 与 `uv run ty check projects/` 通过
- [x] 5.3 `uv run --package aur-auto-update aur-auto-update --list` 能列出
  `vtype-linux-git`
- [x] 5.4 `uv run --package aur-auto-update aur-auto-update -p vtype-linux-git`
  对真实上游跑一次：当前 HEAD 与 `pkgver` 一致时不改文件（预期输出「已是最新」）
- [x] 5.5 `openspec validate --all --strict` 通过
