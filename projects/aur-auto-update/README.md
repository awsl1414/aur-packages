# aur-auto-update

AUR 包自动更新工具：消费 [aur-metadata](../aur-metadata/) 的 API，自动更新 `packages/` 下 PKGBUILD 的版本号与校验和。monorepo 整体说明见根目录 [README](../../README.md)。

## 模块结构

```
src/aur_auto_update/
├── cli.py              # 命令行入口（argparse，entry point 目标）
├── config.py           # 配置加载（config.yaml → Pydantic 模型）
├── constants/          # 枚举定义（ArchEnum, HashAlgorithmEnum）
├── fetcher.py          # HTTP 客户端（httpx，查询 metadata API）
├── parsers/            # 唯一解析器（ApiParser：消费 metadata API 统一响应）
├── pkgbuild_editor.py  # PKGBUILD 编辑器（正则替换）
├── services/           # 核心协调器（PackageUpdater）+ 版本来源与 GitHub 回退
└── utils/              # 工具函数（aria2c 下载器、哈希、URL/版本工具）
```

上游解析优先由本仓库 `projects/aur-metadata` 的
`GET /api/v1/packages/{name}` 接口完成，本工具消费
`{version, urls, download_urls, hashes, hashes_expected}` 结构：`urls` 为原始稳定链接，写入 PKGBUILD
`source_<arch>=()`（QQ 等鉴权源的签名由 DLAGENTS 在 makepkg 阶段完成）；
`download_urls` 为服务端实时生成的可直接下载链接（临时签名、会过期），仅供
本地下载使用，不写入 PKGBUILD；`hashes` 为架构 → 算法 → 校验和，可选字段，
缺失即按未提供处理。

校验和优先取 metadata 响应中的 `hashes`，取不到时本工具下载安装包后本地计算（优先
`download_urls`，缺失退回 `urls`）。缺失校验和不等于跳过校验，回退下载是唯一出路。
字段语义、新鲜度与取数规则见 [metadata 的 API 文档](../aur-metadata/docs/api.md) 的
`hashes` / `hashes_expected`。

**GitHub 回退**：`config.yaml` 中配置了 `github` 段的包，在 metadata 请求失败时改用本地
GitHub release 解析获取版本与下载链接；`GITHUB_TOKEN` 从环境变量读取。`github` 段支持固定 `tag`、
`prerelease`（取列表中最新预发布，可用 `exclude_tags` 排除滚动 tag）以及从 release 正文
（`version.source: body`）取版本，详见 `docs/adding-a-package.md`。未配置 `github` 的包
在 metadata 失败时直接跳过。哪些包配置了该段，以 `config.yaml` 为准。

> 契约约束：客户端要求响应**必须**含 `download_urls` 字段（缺失视为响应契约
> 违规、解析失败）。两成员同仓同步升级即可；若分开部署，须先升 metadata 再升
> updater。

## 使用

```bash
# 在仓库根目录执行
uv run --package aur-auto-update aur-auto-update             # 更新所有包
uv run --package aur-auto-update aur-auto-update -p linuxqq-nt # 更新指定包
uv run --package aur-auto-update aur-auto-update --list        # 列出所有可用包
```

`--config` 可指定配置文件路径（默认 `config.yaml`，相对当前目录）；配置内的
相对路径（`pkgbuild`、`downloads/`）以配置文件所在目录为基准解析。

## 失败语义

各包的更新相互独立：某个包取不到版本、下载失败或 PKGBUILD 缺失，只影响该包，
其余包照常完成。失败包的 PKGBUILD 不会被改写。

- **退出码**：全部成功为 `0`；有包失败，或 `-p` 指定了不在 `config.yaml` 中的包名，
  则为 `1`，即使其余包已经成功
- **失败汇总**：运行结束时列出每个失败包与原因，并按 `notifications` 配置投递一条告警
- **`--summary-file <path>`**：把本轮结果写成下面的 JSON，不改变退出码

```json
{
  "total": 3,
  "succeeded": ["solomd", "rustmusic"],
  "invalid": [],
  "failures": {"qingjian-fcitx5-bin": "无法获取版本信息（metadata API 与 GitHub 回退均失败）"}
}
```

`total` 只统计实际进入更新流程的包，被配置禁用或缺 PKGBUILD 的不计入；进入流程的包
要么在 `succeeded`、要么在 `failures`。`invalid` 是请求了但不在配置中的包名。

汇总文件只在更新流程完整跑完后生成：依赖同步、配置解析失败或进程崩溃时不会有该文件。
定时更新工作流据此区分两种情况：文件存在则按 `failures` 逐包隔离，文件缺失则整体中止。

## 前置依赖

- Python >= 3.13
- aria2c（用于回退多线程下载）
- uv（包管理器）

## 测试

```bash
cd projects/aur-auto-update && uv run pytest
```

`tests/test_package_updater_flow.py` 覆盖非 VCS 包的完整更新链路（metadata 响应 →
取用或下载得到校验和 → 改写 `pkgver`/`pkgrel`/`source_<arch>`/`sums`），用桩替换
metadata 请求与 aria2c 下载；下载路径的校验和走真实 `calculate_file_hash`，服务端命中路径
用响应里的值，全程不触网。
