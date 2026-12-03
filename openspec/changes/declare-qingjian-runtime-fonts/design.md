# Design

## 表现与根因

设置程序 `qingjian-settings` 用自带的 `bamboo-slip` 渲染引擎（基于 cosmic-text / fontdb / swash）绘制整个界面，**不链接 fontconfig，也不扫描系统字体目录**。它在 `crates/bamboo-slip/src/fonts/linux.rs` 里维护一份编译期写死的路径清单，按用途分四组：界面字体、粗体、中日韩字形、emoji。

Arch 上能命中该清单的只有三处：

| 用途 | 清单路径 | Arch 包 |
| --- | --- | --- |
| 界面字体 | `/usr/share/fonts/noto/NotoSans-Regular.ttf` | `noto-fonts` |
| 粗体 | `/usr/share/fonts/noto/NotoSans-Bold.ttf` | `noto-fonts` |
| 中文 | `/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc` | `noto-fonts-cjk` |
| emoji | `/usr/share/fonts/noto/NotoColorEmoji.ttf` | `noto-fonts-emoji` |

Arch 的 `ttf-dejavu` 装在 `/usr/share/fonts/TTF/`，清单一律写成 `.../dejavu/DejaVuSans.ttf` 或 `.../truetype/dejavu/DejaVuSans.ttf`（前者 Fedora、后者 Debian），**两条都不命中**，所以它不能作为界面字体的兜底。

`noto-fonts-emoji` 与本包无强依赖关系：既有 AUR 同名包（`fcitx5-qingjian-bin`）也没声明它，且它的缺失只影响 emoji 字形。

## 两种失败模式

1. **缺中文**：`FontLibrary::build` 逐个尝试 `script_fonts()`，全部 `drawable()` 失败时只记一条 `debug` 日志继续；界面字体（Noto Sans）没有汉字，于是所有汉字落到 `.notdef` 字形——**豆腐块**。语言下拉里的中文、日文、韩文语言名同样受影响，表现为「语言选项消失」，容易被误判成 i18n 资源缺失。
2. **缺界面字体**：`load_first(&platform::ui_fonts())` 返回 `None`，构造函数返回 `RenderError::NoUiFont`，进程以 `Error: Render(NoUiFont { tried: [...] })` 退出——**连窗口都没有**。

两者都不是「可选美化」，是安装后立即可见的缺陷。

## 为什么用 depends 而不是 optdepends

`depends` 的判据是「缺了主功能不可用」。设置程序是本包交付的组成部分（`/usr/bin/qingjian-settings` + `.desktop` 入口），它在这个平台上离开这两组字体就不能正常显示，与 `navicat17-premium-zh-cn` 声明 `fontconfig`/`freetype2` 同类。仓库规范（`docs/packaging-guide.md`）要求 `optdepends` 指向「装了就多一项功能」，而 `noto-fonts-emoji` 符合这个定义，界面与中文字体不符合。

`noto-fonts-cjk` 压缩后约 189 MiB，代价明显，但替代方案不成立：不能把字体文件随包分发（会与上游 `noto-fonts-cjk` 冲突且许可证归属混乱），也不能靠用户自行配置（引擎不读 fontconfig，设置里的 `font` 字段只对候选窗口生效，且需要字族已加载）。

## 未采用的做法

- **打补丁让引擎读 fontconfig**：需要改上游源码并维护 vendored patch，上游已在 issue 里说明「以后读 fontconfig 配置再补」，现在跟着上游清单走即可，等上游支持后本包自然受益。
- **换成 wqy-zenhei 之类的轻量中文字体**：同样不在清单里，需要改上游代码或伪造路径，且字形质量不如 Noto CJK。
- **在 `.install` 里检测并警告**：`.install` 只在安装/升级时执行，用户删掉字体包或换机器后无法再提示；依赖声明才是 pacman 层面可强制的约束。

## 验证方式

- `RUST_LOG=bamboo_slip=debug qingjian-settings`：正常输出 `字体库就绪 faces=4`；缺 CJK 时是 `faces=3`。
- `qingjian-settings --png <目录>`：把各页渲染成 PNG，可直接比对中文是否正常；缺字体时整页汉字为方块。
- `makepkg --printsrcinfo` 核对 `.SRCINFO` 的 `depends` / `optdepends` 与 PKGBUILD 一致。
