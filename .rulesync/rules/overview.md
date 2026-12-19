---
root: true
targets: ["claudecode", "agentsmd", "antigravity-cli"]
description: "aur-packages monorepo overview, commands and conventions"
globs: ["**/*"]
---

# aur-packages

uv workspace monorepo：AUR 包元数据服务 + 自动更新工具 + PKGBUILD 仓库。
根 `pyproject.toml` 为虚拟 workspace 根（不构建、不安装），Python 应用在 `projects/` 下，
均为 src 布局 + `uv_build` 后端的 packaged application。

| 成员 | 说明 | 入口 |
| ---- | ---- | ---- |
| `projects/aur-auto-update` | AUR 包自动更新工具，消费 aur-metadata 的 API 更新 `packages/` 下 PKGBUILD | `aur_auto_update.cli:main` → `aur-auto-update` |
| `projects/aur-metadata` | 包元数据服务（FastAPI + Tortoise ORM/SQLite + APScheduler），追踪上游版本与下载链接 | `aur_metadata.cli:main` → `aur-metadata` |
| `projects/aur-notify` | 故障告警共享库：渠道按 `type` 注册，新增渠道不改调用方 | 库，无入口 |

非 Python 资产在仓库根：`packages/`（活跃 AUR PKGBUILD 与本地源文件）、`archived/`（已归档包快照与台账）、`config.yaml`（updater 配置）、
`docs/`（打包规范、已知问题、添加/归档包流程）、`structure/`（上游包结构快照）。

## 开发命令

```bash
# 依赖统一由根 uv.lock 管理
uv sync

# aur-auto-update（仓库根执行）
uv run --package aur-auto-update aur-auto-update                # 更新所有包
uv run --package aur-auto-update aur-auto-update -p navicat     # 更新指定包
uv run --package aur-auto-update aur-auto-update --list         # 列出所有可用包

# aur-metadata（仓库根或成员目录内均可执行，默认配置路径自动搜索）
uv run --package aur-metadata aur-metadata
uv run --package aur-metadata aur-metadata debug-extract <包名>  # 试提取版本，调试 packages.toml 规则
uv run --package aur-metadata aur-metadata healthcheck           # 探测自身端口是否就绪

# 测试（pytest 配置在各成员 pyproject，须在成员目录内执行）
cd projects/aur-auto-update && uv run pytest
cd projects/aur-metadata && uv run pytest

# 代码检查（ruff/ty 配置在根 pyproject，仓库根执行）
uv run ruff check projects/
uv run ty check projects/
```

**重要**:

- 项目统一使用 `uv` 管理和运行，禁止显式使用 `python` 命令（特殊情况除外）
- 添加依赖：运行依赖进对应成员 `pyproject.toml`（`uv add --package <member> <pkg>`），开发依赖进成员 `dev` 组，ruff/ty 进根 `dev` 组
- 导入使用带包名前缀的绝对导入（如 `from aur_auto_update.services.package_updater import PackageUpdater`、`from aur_metadata.fetcher import Fetcher`）
- 本机配了 PyPI 镜像时，裸 `uv run` / `uv sync` 会把 `uv.lock` 的 registry 改写成镜像地址：验证用 `uv run --frozen`，误改后 `git checkout -- uv.lock`；只有真正改依赖才 `uv lock`
- `ruff format --check` 在仓库里有历史遗留的不合规文件，只格式化自己改动的文件，不做全库格式化

## 关键约定

- **PKGBUILD 规范**：编辑或新建 `packages/` 下的 PKGBUILD 前先读 `docs/packaging-guide.md`（版本、依赖、校验和、source 声明、DLAGENTS、图标与补全安装等）
- **校验和同步**：修改 `packages/` 中的本地源文件（`.sh`、`.desktop`、`.install`）后，必须同步更新 PKGBUILD 中对应校验和（`b2sums`、`sha512sums`），否则 makepkg 校验失败中断构建
- **已知运行时问题**：见 `docs/troubleshooting.md`（捆绑库冲突、makepkg 缓存、deb 数据层格式等）
- **运行配置锚定**：配置内相对路径一律相对配置文件所在目录解析（updater 的 `config.yaml` 在仓库根；metadata 的 `configs/config.toml` 在成员内）；包内静态资源（如 schema.sql）用 `importlib.resources` 加载，禁止 `__file__` 上溯定位
- **模块导入不得产生副作用**：运行配置经构造函数显式注入，禁止模块级读配置/建应用
- **aria2c**：aur-auto-update 的下载器依赖 aria2c，运行前需系统已安装（`sudo pacman -S aria2`）
- PKGBUILD 文件路径相对于仓库根目录

## 兼容性：对外保守，对内零兼容

先判断代码处在边界哪一侧，再决定能不能为旧写法留余地。

**对外（破坏性变更要慎用）** 指任何本仓库之外的人或系统会依赖的东西：

- `aur-metadata` 的 HTTP API：路径、响应字段、业务码、字段语义（契约见 `projects/aur-metadata/docs/api.md`）
- `config.yaml` / `configs/*.toml` 的配置项名称、层级与默认值
- `aur-auto-update` 的 CLI 子命令、参数名与退出码
- 已发布镜像的 tag 约定、AUR 包名与 `provides`/`conflicts`

这些位置**不轻易做破坏性变更**。确实必须破坏时：在 OpenSpec 提案的 What Changes 中标注 **BREAKING**，
写清迁移方式与替代字段，并说明旧形式何时移除；能加可选字段、新版本路径兼容的，就不改旧字段语义。

**对内（不允许保留兼容代码）** 指本仓库自己的两个 Python 应用之间、以及模块内部的调用：

- 不写「兼容旧参数名」的分支、不保留只为老调用方存在的包装函数、不做字段名双向映射
- 两个成员同仓同步发布，升级接口时直接改调用方，不留 shim
- 发现仅因历史原因存在的兼容层，直接删除并在同一变更里改完所有调用点

判断口诀：**跨进程/跨仓库/用户可见 = 对外；同一次提交能一起改掉的 = 对内。**

## 添加新软件包

完整三步流程（PKGBUILD → `projects/aur-metadata/configs/packages.toml` 注册 → `config.yaml` 配置）以
`docs/adding-a-package.md` 为唯一来源，不在其他文件重复。支持 skill 的工具可直接用
`/aur-package-onboarding` 走同一流程。

**校验和计算位置**：新包的获取渠道是 GitHub Releases 或 PyPI 时，校验和一律由
`aur-auto-update` 在 CI 侧下载计算，`packages.toml` 里显式写 `compute_hashes = false`；
其他渠道（国内上游、自有 CDN、需鉴权下载等）不要自行决定，先问用户在哪一侧计算，得到答复再写配置。

## 归档软件包

不再维护的包统一按 `docs/archiving-a-package.md` 归档（`git mv packages/<pkg> archived/<pkg>`、
登记 `archived/README.md`、移除 `config.yaml` 与 `packages.toml` 条目并同步测试断言）。
不要把归档目录放进 `packages/` 内，以免 `push-to-aur.yml` 全量扫描误推。

## 提交规范

[Conventional Commits 1.0.0](https://www.conventionalcommits.org/)，由 `.githooks/commit-msg` 校验；
分支策略与类型表见 `CONTRIBUTING.md`。

## 规格驱动变更（OpenSpec）

行为变更先写提案，再实现：`openspec/changes/<change>/` 下包含 proposal / specs / design / tasks，
完成后 `openspec archive <change>` 把 delta 合入 `openspec/specs/`。
纯文档、纯配置或重构不改变对外行为时，在 `.openspec.yaml` 设 `skip_specs: true`。
`openspec validate --all --strict` 必须通过。

## 指令文件由 rulesync 生成

`AGENTS.md`、`CLAUDE.md`、`.claude/rules/*.md` 均由 `.rulesync/rules/*.md` 生成，**不要直接编辑**。
改 `.rulesync/rules/` 下对应文件后运行 `rulesync generate`，CI 用 `rulesync generate --check` 校验一致性。
`CLAUDE.md` 末尾的 graphify 段由 `graphify claude install` 维护，位于生成围栏之外，可手工保留。
协同工具（rulesync / OpenSpec / graphify）一律使用 latest 版本，不锁大版本；升级后重跑生成命令并提交产物。

## Skills 的维护入口

本地 skill 编辑 `.rulesync/skills/`，不直接改生成的 `.claude/skills/`。
`.claude/skills/` 下的 `humanizer`、`agents-md`、`writing-code-comments` 等外部 skill 来自
`rulesync.jsonc` 的 `sources`，由 `rulesync install` 安装到 `.rulesync/skills/.curated/`（不入库）
后本次生成产出。版本由 `rulesync.lock`（提交入库）钉在具体 commit；改动 skill 内容只能改上游
或改 `ref`，不要直接编辑生成的目录——下次 `install && generate` 会覆盖。
本地同名 skill 优先级高于 .curated。

## 禁止使用弃用功能

不得新增使用任何已弃用 / 已移除 / 已 EOL 的 API、库、CLI 参数或配置项；发现旧写法直接改成官方当前推荐写法，
不要保留兼容分支或只加注释。具体替换对照表见 `.claude/rules/no-deprecated.md`（处理 `projects/**/*.py` 时加载）。
