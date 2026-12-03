# Proposal

## Why

`qingjian-fcitx5-bin` 0.4.0-1 装好后设置程序界面上所有汉字显示为豆腐块，界面上切换语言的下拉里「简体中文 / 繁體中文 / 日本語 / 한국어」也一并消失，只剩 English、Español 这类拉丁文案可读。实测原因是设置程序自带渲染引擎（bamboo-slip + cosmic-text）不读 fontconfig，只在编译期写死的路径清单里找字体；清单中 Arch 可命中的中文路径只有 `noto-fonts-cjk` 提供的 `/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc`，而该包未声明为依赖。

同一清单里的界面字体在 Arch 只能由 `noto-fonts` 提供；两者都缺时设置程序以 `Error: Render(NoUiFont)` 直接退出，连窗口都不会出现。emoji 走同一机制，`noto-fonts-emoji` 缺失时候选窗口里的 emoji 变方块。

## What Changes

- `depends` 增加 `noto-fonts` 与 `noto-fonts-cjk`：设置程序的界面字体与中文字形都来自这两个包，缺失分别导致程序退出与界面豆腐块。
- `optdepends` 增加 `noto-fonts-emoji`：候选窗口 emoji 的字体路径同样在写死清单中，缺失只影响 emoji 显示。
- `pkgrel` 递增到 2，`pkgver` 保持 0.4.0；重新生成并核对 `.SRCINFO`。
- 安装路径、包内容、`provides`/`conflicts`、启动器、`.desktop`、systemd 单元均不变。
- 新增 `docs/troubleshooting.md` 中该包的已知问题条目，记录渲染引擎不读 fontconfig 的表现、清单里的三条 Arch 路径以及排查命令。

## Capabilities

### New Capabilities

- `qingjian-runtime-fonts`: 该包安装后，设置程序的中文界面、界面控件与候选窗口 emoji 必须能正常显示，并且在被依赖的字体包缺失时不会静默退化成豆腐块或直接退出。

### Modified Capabilities

无。

## Impact

只涉及 `packages/qingjian-fcitx5-bin/` 的 `PKGBUILD`、`.SRCINFO`、`README.md` 以及 `docs/troubleshooting.md`。不改 `config.yaml`、`packages.toml`、HTTP API、CLI、updater 策略或容器镜像。

对外影响限于安装时的依赖集合：新装用户会多拉 `noto-fonts`（约 28 MiB 压缩）与 `noto-fonts-cjk`（约 189 MiB 压缩）。已安装用户升级时会因新依赖被 pacman 自动装上，无需手动迁移；不再需要这两个包的用户可用 `pacman -D --asdeps` 回退，但设置程序会重新出现豆腐块。
