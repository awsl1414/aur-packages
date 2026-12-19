---
root: false
targets: ["claudecode", "antigravity-cli"]
description: "PKGBUILD 打包规范要点（编辑 packages/ 下文件时加载）"
globs: ["packages/**"]
---

# PKGBUILD 打包规范（要点）

完整规范见 `docs/packaging-guide.md`，已知运行时问题见 `docs/troubleshooting.md`。
本文件只列最容易踩错、且改错就直接导致构建失败或包损坏的几条。

## 校验和

- 上游下载 URL 的文件名**不含版本号**时（如 `Trae-linux-x64.tar.gz`），必须用 `::` 别名加上 `${pkgver}-${pkgrel}`，否则 `SRCDEST` 缓存旧文件导致校验失败
- 修改本地源文件（`.sh`、`.desktop`、`.install`）后必须同步更新 PKGBUILD 中对应校验和，否则 makepkg 直接中断构建
- 滚动发布源（固定 URL 但内容随版本变化）仍须固定校验和，不能用 `SKIP`；只有 VCS 源（`git+https://`）才用 `SKIP`

## source 声明

- `source_<arch>` 数组中**不能使用 `${CARCH}`**：`makepkg --printsrcinfo` 会就地展开，CI 在 x86_64 上生成 `.SRCINFO` 时会把 aarch64 的 URL 也解析成 x86_64。函数体内使用 `${CARCH}` 是安全的
- 文件名必须唯一（所有包共享 `SRCDEST`），冲突时用 `::` 重命名
- `.install` 文件由 makepkg 自动识别，不加入 `source` 数组

## 依赖

- `depends` 列出所有直接依赖，不重复出现在 `makedepends`；`base-devel` 视为已安装
- 预编译二进制包（Electron tarball / deb / AppImage）先用 `namcap` + `find-libdeps` 分析实际依赖，只声明未捆绑的系统库
- 优先用虚拟包：音频用 `pulse-native-provider`，不要绑定 `libpulse`

## 版本与字段

- `pkgver` 不允许连字符，用下划线替代；修改影响打包输出的字段时递增 `pkgrel`，改 `pkgver` 时 `pkgrel` 重置为 1
- `pkgdesc` 不包含包名（namcap 会警告）
- `license` 用 SPDX 标识符，非标准许可证用 `LicenseRef-`，不用 `custom:`
- 提交前 `.SRCINFO` 必须与 PKGBUILD 同步：`makepkg --printsrcinfo > .SRCINFO`
