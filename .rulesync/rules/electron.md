---
root: false
targets: ["claudecode"]
description: "Electron 应用打包规范（编辑 packages/ 下 Electron 包时加载）"
globs: ["packages/**"]
---

# Electron 应用打包

完整规范见 `docs/electron-packaging.md`，**该文档为唯一来源**，此处只列必须记住的判定顺序。

## 打包前先判定

```bash
uv run --package aur-auto-update aur-auto-update --inspect-electron packages/<pkgname>/PKGBUILD
```

输出结论为 `system` 或 `bundle`，按结论选择布局：

- `system` → 应用代码装 `/usr/lib/<pkgname>/`，`depends` 含 `electronNN`，启动器 `exec /usr/bin/electronNN`
- `bundle` → 完整分发装 `/opt/<AppName>/`，`chmod 4755 chrome-sandbox`

## 判定要点

1. 上游主版本与 Arch 官方 `electronNN` **必须一致**；对不上就用捆绑方案，不要依赖 AUR 的 `electron*-bin`
2. 原生模块出现 `node_module_register` / `node_register_module_v1`（非 N-API）时**不得**替换 Electron
3. 上游自带 `electron-updater` + `app-update.yml` 时不替换（自更新会拉回完整运行时）
4. 上游要求 `ELECTRON_RUN_AS_NODE=1` 只影响启动器写法（见官方 `code.sh`），**不改变** system/bundle 结论

其余细节（SUID 三种处理、跨平台产物剪裁、依赖声明、桌面集成、失败模式表）以
`docs/electron-packaging.md` 为准。
