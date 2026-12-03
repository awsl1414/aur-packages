# Spec Delta

## Purpose

让维护者在默认或独立的共享源缓存中可靠构建 QQ 包，确保下载时使用配方提供的签名逻辑，并继续校验每个架构的官方归档，而不改变用户启动行为。

## ADDED Requirements

### Requirement: 下载与缓存位置解耦

`linuxqq-nt` SHALL 在默认或外置 `SRCDEST` 中使用配方目录下的签名脚本下载源文件，即使路径含空格，并将 URL 和输出文件名作为数据处理。

#### Scenario: 缓存未命中且存在同名脚本

- **WHEN** 从路径含空格的配方目录构建，外置缓存路径也含空格，并且缓存含同名签名脚本和 `json.py`，但没有目标归档
- **THEN** 签名和下载 SHALL 使用配方提供的脚本，不执行缓存中的同名脚本或导入缓存中的 JSON 模块
- **AND** Makepkg SHALL 校验已从 `.part` 移至最终文件名的归档；URL 和输出名中的 shell 元字符不被执行

#### Scenario: 已缓存归档

- **WHEN** 默认或外置缓存中已有归档
- **THEN** Makepkg SHALL 沿用现有缓存和完整性校验规则，不重新签名下载

### Requirement: 声明签名所需的构建依赖

`linuxqq-nt` SHALL 在 PKGBUILD 和生成的 `.SRCINFO` 中声明 `python` 为构建依赖，而非运行依赖。

#### Scenario: 检查构建元数据

- **WHEN** 从修订后的 PKGBUILD 生成 `.SRCINFO`
- **THEN** 两份文件 SHALL 保持构建依赖、三架构源及校验和同步，且 `pkgrel` 高于修复前的同版本配方
