# Electron 应用打包规范

本文档为 `packages/` 下所有 **Electron 预编译二进制包**（tarball / deb / AppImage 形态）的打包规范。
通用打包规则见 [packaging-guide.md](packaging-guide.md)。

**本仓库一律捆绑上游 Electron 运行时**，不使用系统的 `electronNN` 包。

## 一、捆绑方案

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

### 为什么不替换成系统 Electron

Electron 上游与系统包的主版本几乎总是对不上；原生模块可能绑定旧 ABI；上游自带的应用内
更新器会拉回完整运行时并覆盖 `/opt`。替换运行时还要求启动器重写 `resourcesPath`、剔除
`--require` 与入口参数，并逐一验证 `app.isPackaged` 引起的配置目录、CLI 注册路径分支。

代价链条长、收益只有体积，因此本仓库不做。捆绑方案在 ABI 与更新行为上都自洽。

### 启动器与构建选项

`source` 符号链接排除、`options=('!strip' '!debug')`、`flags.conf` 启动脚本模板属于**所有预编译包的
通用规则**，唯一来源为 [packaging-guide.md](packaging-guide.md)「预编译包通用规则」，此处不重复。
Electron 包在其基础上只需要额外处理 `chrome-sandbox`（下节）。

### chrome-sandbox 处理

- 稳定发布用**无条件** `chmod 4755`：文件缺失时 makepkg 立即报错，便于发现上游变更
- nightly / twilight 等结构易变的上游用显式 `if [[ -f ... ]]` 判断并 `warning`
- 禁止 `[[ -f ... ]] && chmod 4755 ...` 短路形式（缺失时完全静默）
- 上游若在启动脚本硬编码 `--no-sandbox`，说明其放弃了沙箱，本仓库**不跟随**：保留 SUID，启动器不加该参数

## 二、跨平台产物剪裁 [项目约定]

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

## 三、依赖声明 [官方规范]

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
- `!strip` 与 `!debug` 必须同时在 `options` 里，避免破坏预编译 ELF 符号表

## 四、桌面集成 [推荐实践]

图标目录、`Icon=` 写法、许可证字段属于通用规则，见 [packaging-guide.md](packaging-guide.md)「图标安装」与「license」。
Electron 包额外需要注意三点：

- `.desktop` 的 `Exec=` 必须指向包在 `/usr/bin/` 安装的图形入口，不能残留上游 `/opt/...` 绝对路径，也不能指向只提供 CLI 的命令。判断依据是实测该命令无参数时是否出窗口
- 上游把 `/usr/bin/<name>` 做成 CLI shim 时（无参数只打印帮助，开窗要 `open` 子命令），另建一个指向 Electron 主二进制的 `/usr/bin/<name>-gui` 并让 `Exec=` 使用。`Orca` 就是这种形态
- `StartupWMClass` 与上游窗口类一致（`xprop WM_CLASS` 实测），否则任务栏图标分组失效
- 许可证：Electron 分发额外带 `LICENSE.electron.txt` 与 `LICENSES.chromium.html`，按上游实际文件安装

## 五、常见失败模式

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| `NODE_MODULE_VERSION` 不匹配 | 替换了 Electron，原生模块绑定旧 ABI | 本仓库不改运行时；若上游自带更新器拉回旧运行时，检查 `electron-updater` 与 `app-update.yml` |
| 任务栏图标重复 | `StartupWMClass` 与窗口类不符 | `xprop WM_CLASS` 实测后修正 |
| 沙箱报错 `SUID sandbox helper binary` | `chrome-sandbox` 缺 SUID，或 `/opt` 挂载 `nosuid` | 恢复 4755；`/opt` 为独立分区时提示用户 |
| 首次启动白屏 | 上游自更新把资源替换成不兼容版本 | 检查 `electron-updater` 与 `app-update.yml` |
| 窗口存在但 `xdotool search --name` 查不到 | 窗口标题是本地化文本（如 `项目列表`） | 用 `xprop -root _NET_CLIENT_LIST` 枚举，不要按标题查 |
