# Tasks

## 1. 依赖声明

- [x] 1.1 `packages/qingjian-fcitx5-bin/PKGBUILD` 的 `depends` 增加 `noto-fonts` 与 `noto-fonts-cjk`，并在注释里写清这两条来自上游写死的字体路径清单、缺失分别导致程序退出与界面豆腐块
- [x] 1.2 `optdepends` 增加 `noto-fonts-emoji`，说明只影响候选窗口 emoji
- [x] 1.3 `pkgrel` 由 1 递增到 2，`pkgver` 保持 0.4.0

## 2. 文档

- [x] 2.1 `packages/qingjian-fcitx5-bin/README.md` 安装说明与打包说明补充字体依赖的原因与排查入口
- [x] 2.2 `docs/troubleshooting.md` 新增「青简（qingjian-fcitx5-bin）」小节，记录渲染引擎不读 fontconfig、清单里命中的三条 Arch 路径、两种失败模式与排查命令（`RUST_LOG=bamboo_slip=debug`、`--png`）

## 3. 产物同步

- [x] 3.1 `makepkg --printsrcinfo > .SRCINFO` 重新生成，核对 `depends` / `optdepends` / `pkgrel` 与 PKGBUILD 一致
- [x] 3.2 `bash -n PKGBUILD` 与 `makepkg --printsrcinfo` 均无报错
- [x] 3.3 以 0.4.0-2 完整重建一次包，`.PKGINFO` 中的 `depend` / `optdepend` 与声明一致

## 4. 验证

- [x] 4.1 实测缺 CJK 字体时设置程序界面汉字全为豆腐块、语言下拉中文条目不可见，且 `字体库就绪 faces=3`
- [x] 4.2 实测 overlay 提供 `/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc` 后同一配置渲染正常、`faces=4`
- [x] 4.3 实测移除 `noto-fonts` 所提供路径后设置程序以 `Render(NoUiFont)` 退出，确认界面字体是运行期硬依赖
- [x] 4.4 与 AUR 上同名包 `fcitx5-qingjian-bin` 的依赖声明交叉核对，记录差异理由（本包额外声明 `gcc-libs` 与两条字体依赖；未声明 `fcitx5-gtk` / `fcitx5-qt` / `fcitx5-configtool`，它们是输入法前端与配置工具，不属于本包运行必需）
- [x] 4.5 `namcap` 对重建后的包无新增 Error 级输出；新出现的 `noto-fonts` / `noto-fonts-cjk` 两条 "may not be needed" 是 W 级误报，已在该字段注释里说明原因
