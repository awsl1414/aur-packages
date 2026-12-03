# Proposal

## Why

新增一个包时要靠人工跑 `aur-metadata debug-extract`、`aur-auto-update -p` 两条命令验证，
它们会真实访问上游：网络不稳时假失败，上游临时改版时结果不可复现，也无法在 CI 中
作为回归。更糟的是，包定义（`packages.toml` / `config.yaml`）与测试里的规则曾各自
维护一份，TOML 改错时测试照样通过。

本变更为「新增/修改包」补齐离线回归：采集链路用真实抓取的上游响应作为夹具、
从真实 `packages.toml` 出发；更新链路用固定输入验证 PKGBUILD 改写行为，使包注册
与更新逻辑的正确性变成可自动执行的测试，而不是一次性手工验证。

## What Changes

- `aur-metadata` 新增 `tests/test_collect_pipeline.py`：对 `packages.toml` 中每个包，
  用真实包定义 → `get_parser` → `FakeFetcher` 喂真实响应夹具 → `PackageService`
  采集成落库，断言版本与各架构 URL；覆盖新增包时 `_SOURCES` 漏补即失败
- `aur-auto-update` 新增 `tests/test_package_updater_flow.py`：非 VCS 包从 metadata
  响应到 PKGBUILD 改写的完整 `update_package`，桩掉 metadata 请求与 aria2c 下载，
  校验和走真实计算
- `tests/fixtures/` 增补真实上游响应（QQ pcConfig、PyPI、SoloMD release、Trae
  国际/国内 manifest、ZCode deb 头部）
- `FakeFetcher` 支持按 URL 匹配的 `dict` 文本，便于多包共用一份桩
- `docs/adding-a-package.md`、两个成员 README 补充离线测试要求与命令
- `.rulesync/rules/aur-metadata.md` 增加「包更新测试必须离线 mock」约定

## Capabilities

### New Capabilities

- `offline-package-tests`: 新增/修改包时，采集与更新链路必须以离线上游响应夹具
  自动验证，且夹具取自真实响应

### Modified Capabilities

（无。既有 `checksum-algorithm` 与 VCS 更新的对外行为不变，本变更只增加测试与文档。）

## Impact

- 测试：`projects/aur-metadata/tests/`、`projects/aur-auto-update/tests/` 新增文件与
  夹具；`tests/fakes.py` 的 `FakeFetcher` 扩展
- 文档：`docs/adding-a-package.md`、`projects/aur-metadata/README.md`、
  `projects/aur-auto-update/README.md`
- 指令：`.rulesync/rules/aur-metadata.md`（生成 `.claude/rules/` 与成员 `AGENTS.md`）
- 无对外契约变更：不改 HTTP API、配置项默认值、CLI 参数或已发布镜像 tag；不触及
  `packages/*/PKGBUILD` 的构建行为
