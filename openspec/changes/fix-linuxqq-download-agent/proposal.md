# Proposal

## Why

`linuxqq-nt` 的下载代理用相对路径调用签名脚本；makepkg 在 `SRCDEST` 中启动代理，缓存外置时会找不到脚本或误用缓存中的同名文件。签名脚本实际调用 `python3`，但配方没有声明这项构建依赖。

## What Changes

- 下载代理始终调用配方目录中的脚本，支持配方与缓存路径含空格；不将路径、URL 或输出文件名解释为 shell 代码。
- 声明 `python` 为构建依赖，隔离签名脚本的 JSON 解析，防止下载目录中的 `json.py` 遮蔽标准库。
- 保留 GetSign、原始 URL、三架构、缓存文件名、`.part` 交接及现有上游校验和。保留 launcher、crash 路径、运行依赖、SUID、许可与打包源。

## Capabilities

### New Capabilities

- `linuxqq-download-agent`：在默认或外置缓存下正确获取并校验 QQ 的源文件。

### Modified Capabilities

无。

## Impact

实施仅涉及 `packages/linuxqq-nt/` 中的 PKGBUILD、签名脚本和 `.SRCINFO`。递增 `pkgrel` 并同步本地脚本的 `b2sums`；不改变 `config.yaml`、包身份、用户命令或默认缓存位置，无需迁移。
