# Spec Delta

## Purpose

使 Navicat 的固定下载链接在同版本重打包时不复用旧的 AppImage 缓存，并使包元数据如实声明现有启动器依赖的系统库。

## ADDED Requirements

### Requirement: 两架构的重打包使用独立缓存
Navicat 两架构的固定下载 URL SHALL 使用包含架构、`pkgver` 与 `pkgrel` 的本地别名；打包从该别名对应的文件解包。

#### Scenario: 同版本重打包复用共享缓存目录
- **WHEN** `pkgver` 不变、`pkgrel` 递增，且共享 `SRCDEST` 保留之前的文件
- **THEN** x86_64 和 aarch64 各使用新的独立文件名；每个架构解包路径与其新别名一致，远端 URL 不变

### Requirement: 声明现有系统库的直接依赖
Navicat 的运行依赖 `depends` SHALL 包含提供现有 preload 目标的 `systemd-libs`，且保留现有 launcher 行为。

#### Scenario: 查询两架构的包元数据
- **WHEN** 从包配方生成 `.SRCINFO`
- **THEN** 两架构共用的 `depends` 中列出 `systemd-libs`，launcher 仍预加载 `/usr/lib/libsystemd.so.0` 并使用原 AppRun 路径
