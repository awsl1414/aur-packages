# Design

## 夹具形态

- 版本来自文本响应的包：存完整真实响应（`.json` / `.html`）
- 版本来自安装包头部的包（qq / zcode）：存真实 deb 前 16KB（`.bin`）。实测
  16KB 足以覆盖 `control.tar`，与生产 `PACKAGE_HEAD_MAX_BYTES`（256KB）提取结果一致
- 真实安装包需签名才可下载（QQ 原始链接返回 403）时，用 `build_deb` 合成等价
  `control` 段；签名 RPC 用 `httpx.MockTransport` 伪造。两处均在测试文件头写明原因

## 为什么不复用 `test_rule_parser`

`test_rule_parser` 从测试内手抄规则构造解析器，与 `packages.toml` 是两份来源，
TOML 改动不会让其失败。新测试改为从真实 `packages.toml` 取规则，规则层断言仍留在
`test_rule_parser`（快速、聚焦），两者职责不重叠。

## `aur-auto-update` 侧的桩边界

只桩两个外部副作用：`fetch_text`（metadata 请求）与 `download_all`（aria2c）。
`PKGBUILDEditor`、`calculate_file_hash`、版本比较、`_handle_version_update` 全部走
真实代码路径，因此断言的是实际写入磁盘的 PKGBUILD 文本，而非中间调用。

校验和期望值由桩写入的字节经真实 `calculate_file_hash` 计算得出，避免手写常量与
生产路径脱节（有一条测试显式验证两者同源）。
