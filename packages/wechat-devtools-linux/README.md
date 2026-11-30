# wechat-devtools-linux

[微信开发者工具](https://github.com/msojocs/wechat-web-devtools-linux) 的 Linux 移植版，
从小程序 IDE 的上游 GitHub Releases 打包（捆绑 Electron 36 运行时）。

## Install

```bash
paru -S wechat-devtools-linux
```

与 AUR 上同一上游的 `wechat-devtools`、`wechat-devtools-bin`、`wechat-devtools-git`、
`wechat-devtools-appimage` 互斥，不能同时安装。移植项目使用 MIT 许可证；微信开发者工具本体的版权归腾讯所有。

## 使用

```bash
wechat-devtools                # 图形界面
wechat-devtools-cli --help     # 命令行（预览、上传、自动化）
```

CLI 与 GUI 共用同一份数据目录（`~/.config/wechat-devtools`）：先在 GUI 里登录，
CLI 才能操作项目；`wechat-devtools-cli open --project <path>` 会唤起已运行的 GUI。

## 数据目录

| 路径 | 用途 |
| ---- | ---- |
| `~/.config/wechat-devtools/app` | 项目缓存、编译产物 |
| `~/.config/wechat-devtools/user` | 登录态与 IDE 配置 |

上游在 `.build_time` 变化时自动清空缓存目录，升级后首次启动会重新编译，属正常现象。

## 说明

- 只提供 x86_64：上游未发布 arm64 产物
- 渲染进程沙箱保留（`chrome-sandbox` 已设 SUID）；上游安装包默认加 `--no-sandbox`，本包不跟随
- 已裁掉 Windows 专属的 `adb-win` 与 `@swc/core-win32-*`（约 67 MB），Linux 上不会加载

## Feedback

Issues and pull requests are welcome at [GitHub](https://github.com/awsl1414/aur-packages).

If this package helps you, consider giving us a ⭐!
