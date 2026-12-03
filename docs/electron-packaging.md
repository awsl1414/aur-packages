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

判定分两类条件：**阻断项**命中即判为捆绑并停止；**提示项**不影响结论，只要求落地时按特定写法处理。

| 检查项 | 命令 | 结论 |
| --- | --- | --- |
| 上游 Electron 版本 | `strings opt/<App>/<binary> \| grep -oP 'Electron/\K[0-9.]+'`，或读 `<app>/version` | 得到 `X.Y.Z`，记主版本 `X` |
| Arch 官方是否提供该主版本 | `pacman -Ss '^electronX$'`（官方只打包[当前受支持的版本](https://archlinux.org/packages/?q=electron)） | 有 → 继续；无 → **捆绑** |
| 原生模块是否全部 N-API | `strings <module>.node \| grep napi_register_module_v1` | 全部命中 → 可换系统 Electron；出现 `node_module_register` / `node_register_module_v1` → **捆绑** |
| 是否要求 `ELECTRON_RUN_AS_NODE=1` | 启动脚本里的 `bin/node` shim、CLI 入口 | 需要 → **不改变结论**，仍可用系统 Electron，但启动器必须按官方 `code.sh` 分两个入口 |
| 是否自带自更新 | 包内有无 `electron-updater` + `app-update.yml` | 有 → 不换（自更新会拉回完整运行时） |

阻断项为：主版本未知、官方无同主版本包、存在传统 ABI 原生模块、上游内置自更新。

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

### 使用共享运行时后的资源与启动参数 [项目约定]

`exec electron "${APPDIR}/app.asar"` 只对「资源都在 asar 里」的应用够用。下面两种形态
需要额外处理，二者都不成立时才按上面的最简启动器：

| 上游形态 | 现象 | 处理 |
| --- | --- | --- |
| 运行时读 `process.resourcesPath` 找模板/插件/预编译产物 | 系统 Electron 下它指 `/usr/lib/electronN/resources`，功能静默缺失 | `--require` 补丁覆盖 `resourcesPath` |
| 应用按 `app.isPackaged` 切分支（配置目录、CLI 注册路径） | 走开发分支（如 userData 变成 `<app>-dev`） | 优先用 `ELECTRON_FORCE_IS_PACKAGED=true` |

不要假设所有提供者的启动器都会设置打包态。需要该变量时，由应用启动器显式设置，
并在 GUI 主进程中验证 `app.isPackaged`。不要用 Node 模式探测 Electron 的 `app` 对象。

应用如果自行解析 argv，确认 Electron 是否留下 `--require`、补丁路径和应用入口。
只移除启动器插入的那一组参数，保留其后的原始用户参数。还应检查 CLI 拉起 GUI 或服务时
是否经过应用启动器，而不是直接执行缺少应用入口的共享 Electron。

实现示例见 `packages/orca-ide/orca-shim.js` 和 `packages/orca-ide/orca-ide.sh`。
Orca 的外部提供者是包级例外，不改变本指南的默认判定。

### 上游要求 ELECTRON_RUN_AS_NODE 时 [推荐实践]

应用若把 Electron 同时当 Node 用（自带 `bin/node` shim、CLI 子命令），**不要**为此放弃系统 Electron；
按官方 `code` 包的 `code.sh` 写法分成两路：环境变量 `ELECTRON_RUN_AS_NODE=1` 时直接
`exec electron "$@"`，否则走 GUI 入口。`wechat-devtools-linux` 走捆绑方案，CLI 保留上游
`bin/node` 注入的参数与环境；以下仅是共享运行时的分流示意：

```bash
[[ "${ELECTRON_RUN_AS_NODE:-}" == "1" ]] && exec /usr/bin/electron@electronversion@ "$@"
exec /usr/bin/electron@electronversion@ "${APPDIR}/app.asar" "$@"
```

判定为 `system` 时，`--inspect-electron` 会在「注意」段提示这一点。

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

### 启动器与构建选项

`source` 符号链接排除、`options=('!strip' '!debug')`、`flags.conf` 启动脚本模板属于**所有预编译包的
通用规则**，唯一来源为 [packaging-guide.md](packaging-guide.md)「预编译包通用规则」，此处不重复。
Electron 包在其基础上只需要额外处理本节的主题：系统 Electron 的启动器（上一节）或捆绑方案的
`chrome-sandbox`（下节）。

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

图标目录、`Icon=` 写法、许可证字段属于通用规则，见 [packaging-guide.md](packaging-guide.md)「图标安装」与「license」。
- `.desktop` 的 `Exec=` 必须指向包在 `/usr/bin/` 安装的实际启动器；命令名不必等于包名，不能残留上游 `/opt/...` 绝对路径
- `StartupWMClass` 与上游窗口类一致（`xprop WM_CLASS` 实测），否则任务栏图标分组失效
- 许可证：Electron 分发额外带 `LICENSE.electron.txt` 与 `LICENSES.chromium.html`，按上游实际文件安装

## 八、常见失败模式

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 启动即退出、无报错 | 换了系统 Electron 但上游用 `process.resourcesPath` 找资源 | 改回捆绑方案，或补 `--require` 路径补丁 |
| `Unknown command: /path/app.asar` | Electron 不剔除 `--require` 与入口参数，应用 CLI 解析到它们 | shim 里从 `argv` splice 掉这两项 |
| `Unknown flag --require` | 同上，`--require <shim>` 留在 argv 里 | 同上 |
| userData 变成 `<app>-dev`、CLI 注册到 `~/.local/bin/<app>-dev` | `app.isPackaged` 为 false | 确认启动包装导出 `ELECTRON_FORCE_IS_PACKAGED=true`，或 shim 里覆盖 |
| `NODE_MODULE_VERSION` 不匹配 | 原生模块非 N-API，绑定旧 ABI | 不得替换 Electron，捆绑上游运行时 |
| 任务栏图标重复 | `StartupWMClass` 与窗口类不符 | `xprop WM_CLASS` 实测后修正 |
| 沙箱报错 `SUID sandbox helper binary` | `chrome-sandbox` 缺 SUID，或 `/opt` 挂载 `nosuid` | 恢复 4755；`/opt` 为独立分区时提示用户 |
| 首次启动白屏 | 上游自更新把资源替换成不兼容版本 | 检查 `electron-updater` 与 `app-update.yml` |
| 窗口存在但 `xdotool search --name` 查不到 | 窗口标题是本地化文本（如 `项目列表`） | 用 `xprop -root _NET_CLIENT_LIST` 枚举，不要按标题查 |

## 九、自动判定

`--inspect-electron` 子命令实现第一节的判定，输入为 PKGBUILD 路径：

```bash
uv run --package aur-auto-update aur-auto-update --inspect-electron packages/orca-ide/PKGBUILD
```

输出上游 Electron 版本、系统是否提供同主版本包、原生模块的 ABI 类型分布，并给出结论
（`system` / `bundle`）。「依据」段是得出该结论的原因；「注意」段不改变结论，只列落地时要处理的事
（如 `ELECTRON_RUN_AS_NODE` 需要双入口启动器）。判定依赖本机已有解包产物（`src/` 或 `pkg/`）；未解包时先执行
`makepkg --nobuild`（会下载并解包到 `src/`）或手动解包。不要加 `--noextract`——它会跳过解包，
`src/` 里不会出现产物。若 deb 只展开到 `data.tar.*`，还要把内层数据归档解包到 `src/` 下的
空目录。清理或隔离旧的解包产物，以免误判上一个版本。
