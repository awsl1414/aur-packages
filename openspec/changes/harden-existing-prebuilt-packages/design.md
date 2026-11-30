# Design

## Context

改动覆盖三个独立的包配方。Navicat 的 updater 在相同 `pkgver` 下发现资产摘要变化时会递增 `pkgrel`；makepkg 按本地别名复用 `SRCDEST`。RustMusic 的 LICENSE 在通用 `source` 中，不属于 updater 管理的两个架构主资产。参见 `proposal.md`。

## Goals / Non-Goals

**Goals:** 每个包仅改已确认的行为；优先使用可重复的本地验证，不把下载新大资产作为实施前置条件。

**Non-Goals:** 本变更不验证 Navicat 内嵌版本或再分发授权，不更改许可处理、AppImage 解包方式或下载策略；不调查 Zen 日期或运行依赖，不更改 RustMusic 主资产及数据层。Electron 不在范围内。

## Decisions

- **Zen：只规范归档内两个探针的权限。** 移除赋予 `4755` 的逻辑。因为复制保留上游模式，对存在的探针仅清除 setuid、setgid、sticky 位，不统一写死 `0755`，避免改普通权限；不存在则跳过。保留 launcher、desktop 和政策文件。
- **Navicat：只改本地文件名并补直接依赖。** 两个 `source_<arch>` 在别名侧使用明确架构和 `${pkgver}-${pkgrel}`；`prepare()` 以 `${CARCH}` 算同名路径，同时用于 chmod 和解包。保持 URL 与原有 BLAKE2b，沿用 updater 的静态 URL 策略，不要求清理共享缓存。直接声明 `systemd-libs`，不通过依赖整个 `systemd` 或更改现用 preload 解决。
- **RustMusic：固定提交，不固定可变分支或 tag。** v0.8.0 对应提交 `cff1abc919efecb116b05a9fdfc1b3b258013f6b` 的 `LICENSE` 用 gh 核对，其字节匹配现有通用 `b2sums`。以 `rustmusic-LICENSE` 为别名并从该名安装到原路径；不使用 `${pkgver}` 生成许可证 URL，也不另写许可证模板。后续许可证变动由维护者独立核对。
- **三包独立发修订。** 原 `pkgver` 保持，分别递增 `pkgrel`，再由 `makepkg --printsrcinfo` 生成双架构 `.SRCINFO`。配方、元数据与验证结果按包独立审查。

## Risks / Trade-offs

- 上游探针可能缺失 → 有探针和无探针分别用 fixture 验证，避免把缺失当成归档权限已覆盖；若有可信归档，再检查实际归档，不运行来源不明的程序。
- Navicat 新别名使首个新 `pkgrel` 无法直接复用旧名缓存 → 允许正常获取资产，不删除旧缓存；用本地占位资产或路径断言验证别名变更，不把它当作验证真实版本或再分发许可。
- RustMusic 固定提交不会随未来许可证变化自动刷新 → 保留现有摘要，未来变更人工核对字节与许可；本次不增加自动更新机制。

## Migration Plan

用户无需改命令或配置。按包审核修订；若某包验收未通过，只撤回该包的配方与对应 `.SRCINFO` 改动，不影响另外两包。本规格阶段不实施、不安装或发布。
