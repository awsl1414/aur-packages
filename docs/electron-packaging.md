# Electron 应用打包规范

本文档为 `packages/` 下所有 **Electron 预编译二进制包**（tarball / deb / AppImage 形态）的打包规范，
是 Electron 相关决策的唯一来源。通用打包规则见 [packaging-guide.md](packaging-guide.md)。

判定可通过自动化命令完成（实现见 `projects/aur-auto-update/src/aur_auto_update/electron_inspector.py`）：

```bash
uv run --package aur-auto-update aur-auto-update --inspect-electron packages/<pkgname>/PKGBUILD
```

---

## 一、先判定使用哪种 Electron [官方规范]

Arch 官方 [Electron package guidelines](https://wiki.archlinux.org/title/Electron_package_guidelines)
要求**优先使用系统 Electron**，只有不满足条件时才允许捆绑上游运行时。

判定顺序（逐条检查，命中即停）：

| 检查项 | 命令 | 结论 |
| --- | --- | --- |
| 上游 Electron 版本 | `strings opt/<App>/<binary> \| grep -oP 'Electron/\K[0-9.]+'`，或读 `<app>/version` | 得到 `X.Y.Z`，记主版本 `X` |
| Arch 官方是否提供该主版本 | `pacman -Ss '^electronX$'`（官方只打包[当前受支持的版本](https://archlinux.org/packages/?q=electron)） | 有 → 继续；无 → **捆绑** |
| 原生模块是否全部 N-API | `strings <module>.node \| grep napi_register_module_v1` | 全部命中 → 可换系统 Electron；出现 `node_module_register` / `node_register_module_v1` → **捆绑** |
| 是否要求 `ELECTRON_RUN_AS_NODE=1` | 启动脚本里的 `bin/node` shim、CLI 入口 | 需要 → 参考官方 `code` 的 `code.sh`，仍可用系统 Electron |
| 是否自带自更新 | 包内有无 `electron-updater` + `app-update.yml` | 有 → 不换（自更新会拉回完整运行时） |

**主版本对不上时不要换。** 用 AUR 的 `electronNN-bin` 顶替系统包，等于放弃系统包的安全更新，
还引入跨多个大版本的 ABI 风险，收益不成立。

## 二、两种方案的目录布局 [官方规范]

| 方案 | 安装位置 | 体积 | 何时用 |
| --- | --- | --- | --- |
| **系统 Electron** | 应用代码 → `/usr/lib/<pkgname>/` | 小（只装 `app.asar`） | 上表全部通过 |
| **捆绑 Electron** | 完整分发 → `/opt/<AppName>/` | 大（含 ~200–300 MB 运行时） | 任一判定失败 |

官方文档原文：

> If the package contains a prebuilt copy of electron, copy the final distribution in its
> entirety to `/opt/appname`. If it is architecture-dependent (without prebuilt electron),
> install `resources/app/` to `/usr/lib/appname/`.

带预编译 Electron 的分发**必然架构相关**。

## 三、系统 Electron 方案 [推荐实践]

```bash
pkgname=example-bin
_electron=39          # 与上游 Electron 主版本一致，且官方仓库存在 electron39

depends=('electron39'   # 直接依赖，由它提供 /usr/lib/electron39
         'gtk3' 'nss' 'alsa-lib' 'at-spi2-core')
optdepends=('libappindicator-gtk3: System tray support')
options=('!strip' '!debug')

package() {
    install -d "${pkgdir}/usr/lib/${pkgname}"
    # 只保留应用代码，丢弃上游 Electron 运行时
    cp -a "${srcdir}/resources/app.asar" "${pkgdir}/usr/lib/${pkgname}/"
    [[ -d "${srcdir}/resources/app.asar.unpacked" ]] &&
        cp -a "${srcdir}/resources/app.asar.unpacked" "${pkgdir}/usr/lib/${pkgname}/"

    install -Dm755 "${srcdir}/${pkgname}.sh" "${pkgdir}/usr/bin/${pkgname}"
}
```

启动器（`/usr/bin/<pkgname>`）：

```bash
#!/bin/bash
set -euo pipefail
APPDIR="/usr/lib/@appname@"
[[ -f "${APPDIR}/app.asar" ]] || { echo "${0##*/}: app.asar missing in ${APPDIR}" >&2; exit 1; }
exec /usr/bin/electron@electronversion@ "${APPDIR}/app.asar" "$@"
```

**前置验证**：上游若用 `process.resourcesPath` 或 `fs` 读取 Electron 安装目录下的资源
（常见于 VSCode 系 fork），必须在启动器里补 `--require` 路径补丁。走不通就退回捆绑方案，
不要堆叠 monkey-patch。

## 四、捆绑 Electron 方案 [项目约定]

完整分发装到 `/opt/<AppName>/`，注意上游目录名大小写（如 `Orca`、`ZCode`）。

```bash
package() {
    install -d "${pkgdir}/opt/${_installdir}"
    cp -a "${srcdir}/." "${pkgdir}/opt/${_installdir}/"

    # 上游 deb postinst 等价物：无 unprivileged user namespace 的主机需要 SUID
    chmod 4755 "${pkgdir}/opt/${_installdir}/chrome-sandbox"
}
```

> 上面的 `_installdir` 只写应用目录名（如 `Orca`、`ZCode`），前缀 `/opt/` 由模板补上。
> 本仓库的 venv 类包则用 `_installdir="/opt/${pkgname}"` 配合 `"${pkgdir}${_installdir}"`——
> 两种写法不要混用，否则安装路径会变成 `/opt/opt/...`。

### source 文件排除（所有预编译包的通用规则）

`source=()` 中的本地文件与下载的源码包以符号链接形式进入 `${srcdir}/`，按文件名模式排除后再
`cp -a`，避免包内出现指向 `$HOME/.cache/` 的悬空链接：

```bash
for f in "${srcdir}"/*; do
    case "${f##*/}" in
        "${_pkgname}.sh"|"${_pkgname}.desktop"|*.tar.*|*.deb|*.AppImage) continue ;;
    esac
    cp -a "$f" "${pkgdir}/opt/${_installdir}/"
done
```

### 构建选项

Electron 预编译二进制包使用 `options=('!strip' '!debug')`，避免破坏符号表。

### 启动脚本

支持用户通过 `${XDG_CONFIG_HOME}/<pkgname>-flags.conf` 传递自定义参数：

```bash
#!/bin/bash
XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
if [[ -f "${XDG_CONFIG_HOME}/${pkgname}-flags.conf" ]]; then
    mapfile -t USER_FLAGS <<<"$(grep -v '^#' "${XDG_CONFIG_HOME}/${pkgname}-flags.conf")"
fi
exec /opt/${pkgname}/${binary} "${USER_FLAGS[@]}" "$@"
```

注意：参数展开中使用 `$HOME` 而非 `~`，因为 `~` 在引号内不会被展开。

**路径耦合风险**：启动脚本中的二进制路径（如 `/opt/${pkgname}/${binary}`）与 PKGBUILD 的
`_installdir` 存在隐式耦合。如果 PKGBUILD 修改了安装路径但未同步更新 launcher 脚本，构建不会
报错但运行时静默失败（`No such file or directory`）。建议在 PKGBUILD 中标注耦合关系：

```bash
# NOTE: launcher.sh hardcodes /opt/${pkgname}/${binary}
# If _installdir changes, the launcher script must also be updated.
install -Dm755 "${srcdir}/launcher.sh" "${pkgdir}/usr/bin/${pkgname}"
```

### chrome-sandbox 处理

- 稳定发布用**无条件** `chmod 4755`：文件缺失时 makepkg 立即报错，便于发现上游变更
- nightly / twilight 等结构易变的上游用显式 `if [[ -f ... ]]` 判断并 `warning`
- 禁止 `[[ -f ... ]] && chmod 4755 ...` 短路形式（缺失时完全静默）
- 上游若在启动脚本硬编码 `--no-sandbox`，说明其放弃了沙箱，本仓库**不跟随**：保留 SUID，启动器不加该参数

## 五、跨平台产物剪裁 [项目约定]

Electron 应用常在 `resources/` 内打包所有平台的原生模块与二进制，运行时只取当前平台。剪裁前先确认目录命名规律，再按 `CARCH` 删除：

```bash
case "${CARCH}" in
    x86_64)  _keep='linux-x64' ;;
    aarch64) _keep='linux-arm64' ;;
esac
for _t in "${pkgdir}/opt/${_App}/resources/targets"/*/; do
    [[ "${_t%/}" == *"${_keep}"* ]] || rm -rf "${_t}"
done
```

两条约束：

- **只删确定不用的平台**；无法判断用途的目录保留，宁可留体积也不要删掉运行时依赖
- 剪裁逻辑带 `case "${CARCH}"` 分支，不写死单架构路径

## 六、依赖声明 [官方规范]

`ldd` + `namcap` 是唯一依据，不从框架推断：

```bash
ldd "${pkgdir}/opt/${_App}/<binary>" | grep 'not found'   # 构建期先自查
namcap *.pkg.tar.zst                                      # 打包后核对
```

Electron 主二进制常见直接依赖（按实际 `ldd` 结果取交集，勿全量照抄）：

```bash
depends=('gtk3' 'nss' 'alsa-lib' 'at-spi2-core' 'cups' 'libdrm' 'mesa' 'libxkbcommon')
```

- 捆绑方案下系统 Electron 包不是依赖，但 `gtk3`/`nss`/`alsa-lib` 等仍需显式声明
- 系统 Electron 方案下把 `electronNN` 写进 `depends`，其自带的库无需重复声明
- `!strip` 与 `!debug` 必须同时在 `options` 里，避免破坏预编译 ELF 符号表

## 七、桌面集成 [推荐实践]

- `.desktop` 的 `Exec=` 必须指向本仓库安装的启动器（`/usr/bin/<pkgname>`），不能残留上游 `/opt/...` 绝对路径
- `StartupWMClass` 与上游窗口类一致（`xprop WM_CLASS` 实测），否则任务栏图标分组失效
- 图标装到 `hicolor`，文件名与 `Icon=` 字段一致（不含扩展名）
- 许可证：包内通常含 `LICENSE.electron.txt` 与 `LICENSES.chromium.html`，按上游实际文件安装；
  `license=` 用 SPDX 标识符，非标准许可证用 `LicenseRef-`

## 八、常见失败模式

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 启动即退出、无报错 | 换了系统 Electron 但上游用 `process.resourcesPath` 找资源 | 改回捆绑方案，或补 `--require` 路径补丁 |
| `NODE_MODULE_VERSION` 不匹配 | 原生模块非 N-API，绑定旧 ABI | 不得替换 Electron，捆绑上游运行时 |
| 任务栏图标重复 | `StartupWMClass` 与窗口类不符 | `xprop WM_CLASS` 实测后修正 |
| 沙箱报错 `SUID sandbox helper binary` | `chrome-sandbox` 缺 SUID，或 `/opt` 挂载 `nosuid` | 恢复 4755；`/opt` 为独立分区时提示用户 |
| 首次启动白屏 | 上游自更新把资源替换成不兼容版本 | 检查 `electron-updater` 与 `app-update.yml` |

## 九、自动判定

`--inspect-electron` 子命令实现第一节的判定，输入为 PKGBUILD 路径：

```bash
uv run --package aur-auto-update aur-auto-update --inspect-electron packages/orca-ide/PKGBUILD
```

输出上游 Electron 版本、系统是否提供同主版本包、原生模块的 ABI 类型分布，并给出结论
（`system` / `bundle`）。判定依赖本机已有解包产物（`src/` 或 `pkg/`）；未解包时先执行
`makepkg --nobuild`（会下载并解包到 `src/`）或手动解包。不要加 `--noextract`——它会跳过解包，
`src/` 里不会出现产物。
