---
name: aur-package-onboarding
description: >-
  在 aur-packages 仓库接入一个新 AUR 包（add or onboard a new AUR package）：从核对上游资产、编写
  PKGBUILD 和 .SRCINFO，到注册 aur-metadata、配置
  aur-auto-update、构建及回放一次升级。用于「添加新包」「接入新上游」；不用于修改现有包、例行更新、独立排障或发布部署。
---
# 新 AUR 包接入

从仓库根目录开始。先读 `docs/adding-a-package.md` 和 `docs/packaging-guide.md`；Electron 包再读 `docs/electron-packaging.md`，遇到已知问题查 `docs/troubleshooting.md`。这些文档是规范来源，本 skill 规定执行顺序和验收证据。

## 1. 确认包名与发布资产

- 核对目标名称是否已被占用、是否和已有包共享命令或安装路径。只声明有实际冲突的包，不沿用其他包名的 `epoch`。
- GitHub 上游用 `gh release view -R OWNER/REPO --json tagName,isDraft,isPrerelease,assets` 查看发布，再用 `gh release download TAG -R OWNER/REPO --pattern 'ASSET' --dir DOWNLOAD_DIR` 下载选定资产。记录发布渠道、原始 tag、准确的文件名、支持架构和许可证；确认同一 release 中没有误选 AppImage、辅助归档或其他产品线。
- 每份下载和每次解包使用各自的空目录。脚本和构建入口放在独立的可信工作目录，用路径参数读产物；静态确认归档顶层和启动脚本后再决定布局。校验和使用字段对应的算法和实际文件，不用 `SKIP` 代替验证。

## 2. 制作首版

- 在 `packages/<包名>/` 编写 PKGBUILD 与所需的本地源文件。确认 `depends` 来自实际链接或运行时调用，桌面 `Exec=` 指向包内实际提供的启动器。只有上游确实支持的架构才写入 `arch`；同步本地源校验和、包 README、结构快照和 `.SRCINFO`（`makepkg --printsrcinfo`）。
- 将上游 tag、Arch 的 `pkgver`、下载 URL 和解包目录分开核对。由 updater 改写的 URL 保持字面量，版本相关的解包路径随版本推导；检查构建时不会从旧的解包目录拷贝文件。

### Electron 应用打包检查

Electron 包一律捆绑上游运行时，装 `/opt/<AppName>/`，不用系统 `electronNN`。核对：

- `chrome-sandbox` 的 SUID（稳定发布用无条件 `chmod 4755`）
- 按 `CARCH` 剔除的无关平台产物：`orcad-template/targets`、`ripgrep`、koffi 的 `musl_*`
- `ldd` + `namcap` 实测的依赖；`options` 含 `!debug`（是否含 `!strip` 按包说明）
- `.desktop` 的 `Exec=` 指向 `/usr/bin/` 启动器，`StartupWMClass` 用 `xprop WM_CLASS` 实测
- 上游 tarball 迁移进来的资源（如 desktop 文件）优先用上游那份，不要另存副本

规范见 `docs/electron-packaging.md`。

## 3. 注册并对齐采集与更新

- 参照 `docs/adding-a-package.md` 添加 `projects/aur-metadata/configs/packages.toml` 和 `config.yaml` 条目。对照 PKGBUILD 的架构、版本映射和资产选择，检查 `projects/aur-metadata/tests/fakes.py` 等受影响的包集合断言；按 `CONTRIBUTING.md` 处理服务版本与锁文件。
- 校验和计算位置：获取渠道是 GitHub Releases 或 PyPI 时写 `compute_hashes = false`（上游与 CI 同在境外）；其他渠道不要自行决定，先问用户在哪一侧计算，得到答复再写配置。
- 用 `uv run --package aur-metadata aur-metadata debug-extract <包名>` 核对采集结果，用 `uv run --package aur-auto-update aur-auto-update --list` 确认 updater 注册。如有 GitHub 回退，用同一个 release 样本核对选中的资产；`github.assets` 不是 glob，只支持精确名或前导 `*` 的后缀匹配。用同后缀的候选资产检查两条规则是否可能选到不同文件。
- 分别记录本地试采集、回退路径和已部署 API 快照。本地解析或回退成功不能证明生产服务已注册；未测试的路径标为未验证。

## 4. 分开验收构建和升级

1. **当前版本**：在干净的 Arch 构建目录验证校验和、构建、检查归档内容及 `.SRCINFO`。有安装授权时才安装精确的目标产物，不覆盖用户配置或卸载其他包；用隔离的应用配置启动，只终止本次启动的进程。CLI 检查实际退出码，GUI 按实际显示后端观察目标窗口和身份，不按本地化标题猜测，也不把进程存活当作窗口就绪。分别报告构建、安装和运行结果。
2. **升级回放**：在临时副本中，用只指向该副本的 updater `--config` 和 `-p <包名>`，将较旧发布更新到较新发布；可用两个历史 release、可控的元数据输入隔离网络，不替换真实改写和哈希计算。检查实际 diff 中的 `pkgver`、`pkgrel`、各架构 URL 和校验和，确认本地源未损坏；重新生成 `.SRCINFO`，用改写后的配方及较新归档干净构建。微信版本的 `-N` tag 到 `_N` `pkgver` 映射、含版本的归档目录与下载 URL 必须一起对上。当前版本「无需更新」、手改配方或仅证明 updater 能改字段，都不算升级构建通过。

汇报选定资产与架构、实际通过的检查、未测项和阻断项。接入工作默认止于本地验证；提交、推送、发布和部署需要各自授权。
