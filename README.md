# aur-packages

> Arch Linux AUR 包维护 monorepo：包元数据服务 + 自动更新工具 + PKGBUILD 仓库

[![Python](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

本仓库为 uv workspace monorepo，包含两个 Python 应用与 AUR 包资产：

| 项目 | 说明 |
| ---- | ---- |
| [`projects/aur-metadata`](projects/aur-metadata/) | 包元数据服务：定时追踪上游版本、下载链接与可选校验和，经 HTTP API 供更新工具查询 |
| [`projects/aur-auto-update`](projects/aur-auto-update/) | AUR 包自动更新工具：消费 aur-metadata 的 API 更新 `packages/` 下 PKGBUILD。校验和优先取 metadata 提供的值，缺失时下载安装包本地计算；metadata 不可用时 GitHub 来源包回退到本地 release 解析 |
| [`projects/aur-notify`](projects/aur-notify/) | 故障告警共享库：邮件 / Bark 渠道与投递编排，供上面两个应用共用 |
| `packages/` | AUR PKGBUILD 与本地源文件（由 CI 在版本更新后自动发布到 AUR） |

## 快速开始

```bash
git clone https://github.com/awsl1414/aur-packages.git
cd aur-packages

# 启用仓库自带的 git hooks（Conventional Commits 校验）
git config core.hooksPath .githooks

# 安装系统依赖（aur-auto-update 的下载器）
sudo pacman -S aria2   # 或 sudo apt install aria2

# 同步依赖（uv workspace，单 uv.lock 管理全部成员）
uv sync

# 更新所有包（仓库根执行；指定包用 -p <name>，可用包列表用 --list）
uv run --package aur-auto-update aur-auto-update

# 启动元数据服务（仓库根或成员目录内执行，默认 :8000）
uv run --package aur-metadata aur-metadata
```

CI 侧可按包触发检查：在 Actions 里手动运行 `Update Packages`，在 `packages` 输入中填一个或
多个包名（逗号或空格分隔，配置键与 `packages/` 目录名都可用）。只填这些包时，只有它们参与更新与提交；
无论填不填，只要包有更新就照常推送 AUR，与定时运行一致。

服务启动后访问 `http://127.0.0.1:8000/docs` 查看交互式 API 文档。

## 文档导航

| 文档 | 职责 |
| ---- | ---- |
| [`projects/aur-metadata`](projects/aur-metadata/) / [`projects/aur-auto-update`](projects/aur-auto-update/) | 各成员的使用、配置与部署 |
| [`projects/aur-metadata/docs/api.md`](projects/aur-metadata/docs/api.md) | HTTP API 契约（路由、响应、业务码） |
| [`docs/adding-a-package.md`](docs/adding-a-package.md) | 添加新软件包的完整流程 |
| [`docs/archiving-a-package.md`](docs/archiving-a-package.md) | 归档与恢复软件包的完整流程（台账见 [`archived/README.md`](archived/README.md)） |
| [`docs/packaging-guide.md`](docs/packaging-guide.md) | PKGBUILD 打包规范 |
| [`docs/electron-packaging.md`](docs/electron-packaging.md) | Electron 包：捆绑运行时、sandbox、产物剪裁 |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | 各包已知运行时问题与处理 |
| [`openspec/`](openspec/) | 行为规格与变更提案（spec-driven，归档后合入 `openspec/specs/`） |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 贡献流程（分支、commit 规范） |

开发命令速查与 agent 工作规范见 [AGENTS.md](AGENTS.md)（由 `.rulesync/rules/` 生成，勿直接编辑）。

## 贡献

欢迎贡献！请阅读 [贡献指南](CONTRIBUTING.md)。

## 许可证

MIT License
