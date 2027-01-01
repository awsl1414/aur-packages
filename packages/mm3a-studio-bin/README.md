# mm3a-studio-bin

MOONDROP MM3A (MD-SP-007) 桌面控制台、单拥有者硬件守护进程与 CLI，直接使用 [awsl1414/mm3a-studio](https://github.com/awsl1414/mm3a-studio) GitHub Releases 发布的原生 Arch Linux `pacman` 产物（`x86_64` 与 `aarch64`）。

## 打包说明

- 仅从上游 `.pkg.tar.zst` 中解包 `usr/` 目录，避免将上游包内 `.PKGINFO` / `.MTREE` / `.BUILDINFO` / `.INSTALL` 混入最终软件包。
- 安装时通过 `mm3a-studio-bin.install` 安全重载 udev 规则（在 chroot / 容器 / 无 udevd 环境中自动跳过，不中断事务）。
- 提供 `mm3a-studio=${pkgver}`，与源码包 `mm3a-studio`、`mm3a-studio-git` 互斥。
- 首次正式 Release（`v1.0.0`）发布前，`b2sums_x86_64` 与 `b2sums_aarch64` 暂为 `SKIP` 占位；发版后由 `aur-auto-update` 自动计算并写入真实校验和。

## 安装与使用

### 1. USB-C / HID 设备权限

安装后会自动部署 `/usr/lib/udev/rules.d/70-mm3a-studio.rules` 并尝试重载 udev 规则。若已插入设备仍无访问权限，请重新插拔 USB-C 数据线。

### 2. 用户级后台守护进程

如需启用单拥有者硬件控制守护进程（监听 `$XDG_RUNTIME_DIR/mm3a-daemon.sock`）：

```bash
systemctl --user enable --now mm3a-daemon.service
```

升级软件包后可重启服务以加载新版本：

```bash
systemctl --user restart mm3a-daemon.service
```

### 3. 启动入口

- 桌面应用：`mm3a-studio`（应用菜单项 `/usr/share/applications/mm3a-studio.desktop`）
- 命令行工具：`mm3a-cli`
- 守护进程：`mm3a-daemon`
