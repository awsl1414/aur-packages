# Tasks

## 1. GUI 配置与读取

- [x] 1.1 在 GUI wrapper 中读取 XDG flags 文件，包 README 写明文件路径、每行一个字面参数及仅 GUI 生效。用隔离 HOME/XDG 和记录 NUL 分隔 argv 的自制 Electron stub 核对自定义 XDG 和默认路径、文件缺失/为空/只有注释、空白与缩进注释、空格/反斜杠/glob 字面值、末行无换行及参数顺序；显式传入的空调用参数仍保留。核对 CLI 文件和两入口不变。

## 2. 构建标记与缓存

- [x] 2.1 实现比较状态分流与同目录标记暂存。以临时 APPDIR 和同一 stub 验证首次只写标记、相等不重写、确认变化才清理三个原目录，以及缺上游标记、注入比较 I/O 错误、比较为变化后注入复制失败时均保留三处缓存与旧标记、非零退出且未调用 stub；检查无暂存文件残留和 `.install_path` 行为不变。运行 `bash -n`，记录 fixture 结果；不运行任何上游二进制。

## 3. 打包集成验证

- [x] 3.1 保持 `pkgver` 并递增 `pkgrel`；用 `b2sum` 更新 `b2sums` 中 `wechat-devtools.sh` 对应项，不改其他摘要和源；重新生成 `.SRCINFO`，核对 `makepkg --printsrcinfo` 一致及变更范围。
- [x] 3.2 在 x86_64、非 root、所需工具及依赖已就绪且缓存 `WeChat_Dev_Tools_v2.02.2609250-2_x86_64_linux.tar.gz` 匹配 `b2sums_x86_64` 时，用隔离构建/产物目录及已缓存源完成一次本地 `makepkg`（不安装依赖、不拉新资产）；条件缺失则记录具体阻塞，不以其他版本代替。只读检查包归档：新 pkgrel、GUI wrapper 内容、原 CLI 和 desktop 入口、原 `/opt` 布局和归档内 `electron/chrome-sandbox` 的 4755。构建与 stub 测试不等于真实 GUI 或宿主机沙箱验证；本阶段不运行应用、不装包、不发布。

## 4. 验证记录

- `bash -n` 和实际修改后 launcher 的隔离 fixture 通过（仅替换 `APPDIR`，Electron 为自制 argv stub）；日志与脚本：`/tmp/wechat-apply.aBbKdS/fixture.log`、`/tmp/wechat-apply.aBbKdS/test-gui.sh`。
- 同版本 x86_64 缓存源 BLAKE2b 匹配；隔离目录 `makepkg` 成功，HTTPS 下载代理禁用。`.SRCINFO` 与生成结果一致，归档版本为 `2.02.2609250_2-2`；两个命令与桌面条目字节核对通过，归档沙箱文件为 root:root、4755。见 `/tmp/wechat-apply.aBbKdS/build.log` 与 `/tmp/wechat-apply.aBbKdS/archive.log`。
- 离线 `ruff`、`ty` 通过；两个成员的 pytest 基线与变更后均通过（变更后分别 172、247 个用例，metadata 有 4 条警告）。日志在 `/tmp/wechat-apply.aBbKdS/`。

## 5. 提交前回归修复

- [x] 5.1 显式依赖 `util-linux`，按配置锁住构建标记比较至提交，释放后才启动 Electron；用受控交错的两个真实 wrapper 进程验证只清理一次且 GUI 不继承锁，重跑此前 marker/flags fixture。
- [x] 5.2 确认 CLI 交接目标和环境，再在包内以指向公开 GUI wrapper 的 symlink 替换 `bin/wechat-devtools`。用 argv stub 验证交接、普通 CLI Node bootstrap 及两个公开入口；同步 `b2sums` 和 `.SRCINFO`，保持未发布的 `pkgrel=2`，离线重建并核对归档中的 symlink、入口和沙箱。

回归日志见 `/tmp/wechat-review.0wvyeM/`：`fixture.log` 和 `race.log` 验证原用例、并发只清一次、两次重建缓存均保留且 Electron stub 未继承锁；`cli.log` 验证普通 CLI 的 Node 模式、环境与参数，以及 GUI 交接的 symlink 和参数。`build.log` 与 `archive.log` 记录同版缓存源离线重建、内部 symlink、两个命令和 root:root 4755 沙箱；未运行上游 JS 或 Electron。

## Workflow follow-up

- 尚未验证真实 GUI 启动及宿主机沙箱；需在另行授权安装和启动应用的环境中验证，不计入本次静态产物检查。未安装、发布或运行上游应用。
