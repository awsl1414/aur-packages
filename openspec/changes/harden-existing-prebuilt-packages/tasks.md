# Tasks

## 1. Zen Twilight 探针权限

- [x] 1.1 仅在 `packages/zen-browser-twilight-bin/PKGBUILD` 移除给 `glxtest`、`vaapitest` 赋 SUID 的行为，归档中的两个探针不得有特殊权限位；保持现有 `pkgver` 并递增该包 `pkgrel`，生成 `.SRCINFO`。用带探针和无探针的本地 fixture 验证归档清单：存在时普通权限不变且无特殊权限，不存在时仍成功；核对双架构 `.SRCINFO` 与 `makepkg --printsrcinfo` 输出一致，源摘要、依赖、launcher 与 desktop 入口不变。

## 2. Navicat 缓存和 launcher 依赖

- [x] 2.1 在 `packages/navicat17-premium-zh-cn/PKGBUILD` 的两架构 AppImage 别名与解包文件名加入 `${pkgrel}`，声明直接依赖 `systemd-libs`；保持现有 `pkgver` 并递增该包 `pkgrel`，生成 `.SRCINFO`。用本地占位资产或路径断言验证同一 `pkgver` 的两个 `pkgrel` 在共享 `SRCDEST` 不会命中同名文件，两架构分别按当前别名解包；核对双架构 `.SRCINFO` 与 `makepkg --printsrcinfo` 输出一致，依赖包含 `systemd-libs`，URL、BLAKE2b、launcher 的 `LD_PRELOAD` 和安装路径均不变。

## 3. RustMusic 固定许可证来源

- [x] 3.1 在 `packages/rustmusic/PKGBUILD` 固定 LICENSE 到 v0.8.0 对应的提交并用 `rustmusic-LICENSE` 缓存，仍安装到 `/usr/share/licenses/rustmusic/LICENSE`；保持现有 `pkgver` 并递增该包 `pkgrel`，生成 `.SRCINFO`。用固定提交的文本验证现有 `b2sums` 无需更新，验证通用 `LICENSE` 即使预存于共享 `SRCDEST` 也不会被选用或覆盖；核对双架构 `.SRCINFO` 与 `makepkg --printsrcinfo` 输出一致，主资产 URL、摘要、抽取逻辑及安装路径不变。
