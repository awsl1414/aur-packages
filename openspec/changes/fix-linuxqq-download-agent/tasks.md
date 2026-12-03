# Tasks

## 1. 配方和签名流程

- [x] 1.1 在 `packages/linuxqq-nt/PKGBUILD` 声明 `makedepends=('python')`，不改运行依赖。
- [x] 1.2 按设计固定代理命令，导出配方脚本绝对路径，将 `%u` 和 `%o` 作为独立参数传递。仅将 `linuxqq-get-url.sh` 的 Python 调用改用隔离模式，保留其独立调用、URL、签名请求和写出行为。
- [x] 1.3 递增 `pkgrel`，更新通用 `b2sums` 中签名脚本对应项，重新生成 `.SRCINFO`；比对 launcher 校验和与三架构源及校验和均未改变。

## 2. 下载路径回归

- [x] 2.1 用实际修订版中的代理和脚本重跑临时离线 `makepkg --verifysource`：默认/外置缓存、普通/含空格路径、同名缓存脚本和恶意 `json.py`、URL/输出名元字符、签名失败非零退出、`.part` 交接和最终 BLAKE2 校验；验证有效缓存不会重新签名、损坏缓存不能跳过校验。
- [ ] 2.2 验证干净构建环境能通过 `makedepends` 得到 `python3`，并核对 `x86_64`、`aarch64`、`loong64` 的 `.SRCINFO` 字段和独立调用模式。真实上游全架构下载另行授权，不能以离线样本代替。

## 3. 范围审查

- [x] 3.1 检查 `bash -n`、`makepkg --printsrcinfo` 及目标变更的 OpenSpec 严格校验；确认 launcher、XDG crash 路径、SUID、许可、产品源和运行依赖均未碰。将实际验证结果记录在此。

## 验证记录

- 用实际配方临时副本（只替换架构归档 URL 与摘要）及实际签名脚本运行 makepkg 7.1.0；四组默认／外置及空格路径、缓存命中、坏哈希和签名失败均符合预期。替身验证了参数传递、cookie 和签名请求、`.part` 的交接和最终 BLAKE2 校验；三架构独立调用仅以替身验证。脚本与日志：`/tmp/qq-apply.5cPD5U/`。
- `bash -n`、`makepkg --printsrcinfo` 一致性及目标 OpenSpec 严格校验通过；真实三架构 URL 与摘要、launcher 摘要及包的运行时设置保持不变。
- 本机 pacman 确认 `python` 提供 `/usr/bin/python3`。未改变或安装宿主依赖，未验证全新构建环境的安装，也未联系上游或下载归档；因此 2.2 保持未完成。
