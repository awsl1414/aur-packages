# Tasks

## 1. 打包层

- [x] 1.1 在 `package()` 中新增 `/usr/bin/orca-ide-gui` 链接到 `/opt/Orca/orca-ide`，`.desktop` 的 `Exec` 改为 `/usr/bin/orca-ide-gui %U`，保留 `/usr/bin/orca-ide` 指向 CLI shim。
- [x] 1.2 `conflicts` 增加 `orca-ade-bin`，`pkgrel` 递增到 2；`pkgver`、`source`、校验和不变。
- [x] 1.3 重新生成 `.SRCINFO`，与 `makepkg --printsrcinfo` 输出逐字节一致。

## 2. 文档

- [x] 2.1 `docs/electron-packaging.md` 的桌面集成规则改为「指向图形入口」，补 CLI shim 情形与判断方法。
- [x] 2.2 包 README 更新互斥列表、启动方式与 `/usr/bin/orca-ide-gui` 说明，去掉「`orca-ide` 兼作 GUI」的错误描述。

## 3. 验证

- [x] 3.1 隔离 HOME 下分别执行 `/usr/bin/orca-ide`（帮助文本）、`/opt/Orca/orca-ide <file>`、`/tmp/.../orca-ide-gui <file>`（建窗）与 `orca-ide open`（status 显示 `desktopWindowStatus: available`）。
- [x] 3.2 用缓存的上游 deb 与 LICENSE 在临时目录完成离线 `makepkg`，产出 `orca-ide-1.4.287-2-x86_64.pkg.tar.zst`；只读核对归档内 `.desktop` 的 `Exec`、两个 `/usr/bin` 链接、`chrome-sandbox` 4755 与 `.PKGINFO` 的 `pkgver`/`conflict`。
- [x] 3.3 归档产物尚未安装到主机：需要用户执行 `sudo pacman -U`，安装后按 3.1 的方式再走一次菜单入口。

## 4. 验证记录

- 构建日志与产物：`/tmp/orcabuild2.fpIk1z/`，归档 `orca-ide-1.4.287-2-x86_64.pkg.tar.zst`，源缓存来自 `~/.cache/paru/clone/orca-ide/`，`b2sums` 与 `b2sums_x86_64` 校验通过。
- 归档核对：`Exec=/usr/bin/orca-ide-gui %U`；`usr/bin/orca-ide -> /opt/Orca/resources/bin/orca-ide`；`usr/bin/orca-ide-gui -> /opt/Orca/orca-ide`；`opt/Orca/chrome-sandbox` 为 `-rwsr-xr-x root root`；`.PKGINFO` 中 `pkgver = 1.4.287-2` 且六条 `conflict`。
- 未验证项：真实桌面菜单点击、文件管理器双击文件、`xdg-open orca://` 的端到端流程，以及 aarch64 构建。这些需要安装新包后的主机环境。
