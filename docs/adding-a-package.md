# 添加新软件包

本文档是添加新包流程的唯一来源：从 PKGBUILD 编写、元数据注册到 updater 配置的完整三步。

## 第 1 步：编写 PKGBUILD

在 `packages/` 目录中创建以包名命名的子目录，编写 PKGBUILD。

> **CI 行为**：定时工作流推送被 updater 改写的配方，以及 AUR 上尚不存在的新包。
> metadata 是否注册不影响首次发布判断。手动全量推送也会扫描包目录；不要把未完成的包当作发布候选。
> 单个包更新或 `.SRCINFO` 生成失败只隔离该包：其余有改动的包照常提交并推送，工作流整体
> 仍显示为失败并列出失败包。因此新包要等首轮更新成功后才会首次发布，等不及时可用手动全量推送。

- **必须遵守** [打包规范](packaging-guide.md)（版本、依赖、校验和、source 声明等）
- 修改 `source=()` 中的本地文件时同步校验和；`.install` 用 `install=` 声明，不加入 `source=()`。

## 第 2 步：注册元数据采集

在 `projects/aur-metadata/configs/packages.toml` 中添加 `[[packages]]` 采集定义（版本源、架构、调度周期）。服务启动时会幂等同步进 DB `packages` 表，此即包注册；改完可用 `uv run aur-metadata debug-extract <包名>` 试提取调试。

选择解析方式（按优先级）：

1. **`parser_type = "rule"`**：简单数据源（HTML/JSON 的单点提取），用声明式规则表达（xpath/css/jmespath/re，见 `src/aur_metadata/parsers/rule.py`）。上游有多种可选形态时，把规则写成表列表按序 fallback（`[[packages.parser_config.version]]` 重复声明）
2. **`parser_type = "rule-deb"`**：版本取自 deb 安装包头部、URL 由规则提取的组合
3. **专属解析器**：以上都表达不了时（鉴权下载、跨架构一致性校验等），在 `src/aur_metadata/parsers/` 实现并注册进 `_PARSER_REGISTRY`

字段说明与 TOML 子表头注意事项见 `configs/packages.toml` 文件头注释。

**校验和在哪里算**：默认由 updater 在 GitHub Actions 里下载安装包后计算。新增包按渠道定：
获取渠道是 GitHub Releases 或 PyPI 时，显式写 `compute_hashes = false`；其他渠道（国内上游、
自有 CDN、需鉴权下载等）不要自行决定，先问用户在哪一侧计算，得到答复再写配置。

上游在国内、境外下载慢或不稳的包声明 `compute_hashes = true`，改由 metadata 服务在采集时
下载并计算。计算位置只有这一个开关，`config.yaml` 不设对应项；上游文件很大时把采集周期调长。
字段语义与取数规则见 `projects/aur-metadata/docs/api.md` 的 `hashes` / `hashes_expected`。

## 第 3 步：配置 updater

在 `config.yaml`（仓库根）中添加包配置：

| 字段 | 必填 | 说明 |
| ---- | ---- | ---- |
| `name` | ✓ | metadata 注册的包名 |
| `pkgbuild` | ✓ | PKGBUILD 路径（相对 `config.yaml` 所在目录） |
| `arch` | ✓ | 架构列表，须与 `packages.toml` 的 `archs` 一致。上游只发部分架构时两者都只列已发布的 |
| `update_source_url` | — | 是否用 metadata 返回的 URL 更新 PKGBUILD 的 source 字段（默认 true；为 false 时只更新版本与校验和） |
| `enable` | — | 是否启用该包（默认 true） |
| `hash_algorithm` | — | 包级哈希算法覆盖，默认继承 `settings.hash_algorithm` |
| `github` | — | GitHub 来源包的回退配置（见下） |

`github` 段用于 metadata 服务不可用时回退到本地 release 解析，字段：

| 字段 | 必填 | 说明 |
| ---- | ---- | ---- |
| `repo` | ✓ | `owner/repo` |
| `tag` | — | 固定 release tag；留空则用 `/releases/latest`（`prerelease: true` 时改取 releases 列表） |
| `prerelease` | — | `true`：取 releases 列表中最新的 `prerelease=true` 且非 draft 的发布，与 `tag` 互斥 |
| `exclude_tags` | — | 仅配合 `prerelease`，匹配该列表中精确 tag 或 fnmatch 通配（如 `nightly`、`nnlm-*`）的发布不参与选择 |
| `version` | ✓ | 版本提取规则（表或表数组）。`source` 为 `tag_name`/`name`/`body`（release 正文），`regex` 提取，`group` 取捕获组或 `template` 拼接；多条规则按序 fallback |
| `assets` | ✓ | 架构 → asset 匹配规则。含通配符（`*` `?` `[`）按 fnmatch 整名匹配（`*x86_64.tar.gz` 即后缀匹配，`app-*-amd64.deb` 可跳过文件名里的版本号），否则精确匹配文件名；键须覆盖 `arch` 清单 |

该段的规则与 `projects/aur-metadata/configs/packages.toml` 中的采集规则作用相同，
新增或修改 GitHub 包时两处须同步维护。

## 验证

```bash
# 注册检查：metadata 侧试提取（GitHub 源需 GITHUB_TOKEN，否则匿名 60 次/时容易 403）
uv run aur-metadata debug-extract <包名>

# 更新链路：updater 侧看到包并可更新
uv run --package aur-auto-update aur-auto-update --list
uv run --package aur-auto-update aur-auto-update -p <包名>

# 构建（使用干净的源码目录）
(cd packages/<包名> && makepkg)
# 经授权后，安装本次构建生成的准确产物路径
sudo pacman -U <本次构建的包文件>
```

### 补离线测试（必做）

上面两条命令会真实访问上游；网络不稳或上游临时变更时它们会失败，且每次新增包
都要人工执行。注册完成后必须补一份离线测试，把「采集」与「更新」两条链路都覆盖：

1. **metadata 采集**：在 `projects/aur-metadata/tests/test_collect_pipeline.py` 的
   `_SOURCES` 补一项。放一份**真实抓取**的上游响应到 `projects/aur-metadata/tests/fixtures/`
   （`.json`/`.html`；版本取自安装包头部的包再存前若干 KB 的 `.bin`），写清期望的
   版本与各架构 URL。该测试从真实 `packages.toml` 取规则、经 `get_parser` 构造解析器、
   用 `FakeFetcher` 喂夹具跑完整采集落库，不触网。
   `test_every_package_has_offline_coverage` 会在漏补时失败。
2. **updater 更新**：非 VCS 包在 `projects/aur-auto-update/tests/test_package_updater_flow.py`
   已有通用用例覆盖 `update_package` 全流程（metadata 响应 → 桩下载 → 真实哈希 →
   改写 PKGBUILD），输入是固定的最小 PKGBUILD；新增包一般无需新增用例，仅当包有
   特殊 source 形态时才补。
3. 跑测试确认：`cd projects/aur-metadata && uv run pytest`、
   `cd projects/aur-auto-update && uv run pytest`。

真实响应无法获取的环节（如需要签名的鉴权源）用结构等价的桩，并在测试文件头写明
原因；不要用随意编造的占位数据代替真实链接。
`debug-extract` 输出的版本要符合配方的 `pkgver` 格式，不要求与本地已打包版本相同。
升级验收在临时配方上运行 updater，再构建实际改写后的配方；同版本无变化不能验证升级。

按包实际提供的入口做冒烟验证：CLI 核对退出码；桌面应用核对可见窗口与 `.desktop`，
X11/XWayland 可用 `xprop -root _NET_CLIENT_LIST`，原生 Wayland 须使用对应合成器的窗口信息。

## 全链路检查清单

除了配方，还需核对以下接入和维护文件：

| 位置 | 检查 |
| ---- | ---- |
| `projects/aur-metadata/configs/packages.toml` | `[[packages]]` 条目，`archs` 只列上游真实发布的架构 |
| `config.yaml` | 包配置；`github` 段规则与上表**必须一致**，`arch` 与 `archs` 对齐 |
| `projects/aur-metadata/tests/fakes.py` | 默认包名集合与采集配置一致 |
| `packages/<包名>/README.md` | 安装与使用说明 |
| `structure/<包名>.txt` | 解包结构快照，便于后续排查 |
| `.SRCINFO` | `makepkg --printsrcinfo > .SRCINFO`，须与 PKGBUILD 同步 |

CI 的推送矩阵按 `packages/*/` 目录自动发现，无需在 workflow 里登记。
