---
root: false
targets: ["claudecode"]
description: "Electron 应用打包规范（编辑 packages/ 下 Electron 包时加载）"
globs: ["packages/**"]
---

# Electron 应用打包

完整规范见 `docs/electron-packaging.md`，**该文档为唯一来源**，此处只列必须记住的要点。

## 一律捆绑上游运行时

本仓库**不**把 Electron 包改成依赖系统 `electronNN`。完整分发装 `/opt/<AppName>/`，
`chmod 4755 chrome-sandbox`。理由与代价见 `docs/electron-packaging.md`「为什么不替换成系统 Electron」。

## 捆绑方案的要点

1. 完整分发装 `/opt/<AppName>/`，目录名大小写与上游一致（如 `Orca`、`ZCode`）
2. `chrome-sandbox` 稳定发布用无条件 `chmod 4755`；结构易变的上游用 `if [[ -f ... ]]` 判断并 `warning`
3. 按 `CARCH` 剔除无关平台的预编译产物（`orcad-template/targets`、`ripgrep`、koffi 的 musl 目录等）；
   无法判断用途的目录保留
4. 依赖用 `ldd` + `namcap` 实测，不从框架推断；`options=('!strip' '!debug')` 必须同时存在
5. `.desktop` 的 `Exec=` 指向 `/usr/bin/` 的图形入口；上游把 `/usr/bin/<name>` 做成 CLI shim 时另建 `<name>-gui` 链接，`StartupWMClass` 用 `xprop WM_CLASS` 实测

其余细节（依赖声明、桌面集成、失败模式表）以 `docs/electron-packaging.md` 为准。
