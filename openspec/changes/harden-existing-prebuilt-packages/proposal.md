# Proposal

## Why

Zen Twilight 的包装把图形探针提权为 root SUID；Navicat 在同版本重打包时可能复用旧 AppImage，且 launcher 直接使用的系统库未声明；RustMusic 以通用文件名缓存可变分支上的许可证。三项可独立修复，不必等待其他上游资产调查。

## What Changes

- Zen Twilight：不再给 `glxtest`、`vaapitest` 设置 root SUID；归档中若存在探针，保留普通权限，不带特殊权限。
- Navicat：两架构的 AppImage 本地别名和解包路径包含 `pkgrel`，保留原下载链接；声明现有 `LD_PRELOAD` 所需的 `systemd-libs`。
- RustMusic：从 v0.8.0 对应的不可变提交获取相同的 LICENSE 字节，以包专属文件名缓存，安装路径不变。
- 三包各自递增 `pkgrel`，重新生成并核对 `.SRCINFO`，保持 `pkgver` 不变。

## Capabilities

### New Capabilities

- `zen-twilight-probe-permissions`：图形探针的归档权限。
- `navicat-appimage-packaging`：固定源的版本化缓存和 launcher 运行依赖。
- `rustmusic-license-source`：可重现且与其他包隔离的许可证来源。

### Modified Capabilities

无。

## Impact

实施只涉及三个包的 `PKGBUILD` 和 `.SRCINFO`；不改 `config.yaml`、元数据配置、HTTP API、CLI 或 updater 策略。不改 AUR 包名、provides/conflicts、launcher、desktop 入口、安装路径或 hash 值，无需用户迁移。Zen 版本日期解析和依赖、Navicat 真实资产版本和再分发许可、RustMusic 主资产和抽取逻辑不在范围内。
