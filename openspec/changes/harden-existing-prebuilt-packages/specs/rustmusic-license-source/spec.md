# Spec Delta

## Purpose

让 RustMusic 的许可证不受上游分支变动和其他包缓存文件的影响，并保留已核实的上游文本、摘要和对外安装路径。

## ADDED Requirements

### Requirement: 许可证使用固定来源
RustMusic 的许可证来源 SHALL 固定到 v0.8.0 对应的不可变提交，沿用当前通用 `b2sums` 值，并安装至 `/usr/share/licenses/rustmusic/LICENSE`。

#### Scenario: 主分支随后发生变化
- **WHEN** 上游 `main` 更新后从干净缓存获取许可证
- **THEN** 两架构使用的许可证字节仍与所固定提交相同、通过原有摘要校验，且最终安装路径不变

### Requirement: 许可证使用包专属缓存名
RustMusic 的许可证本地别名 SHALL 与共享 `SRCDEST` 中通用的 `LICENSE` 文件名隔离。

#### Scenario: 其他包已在共享目录缓存 LICENSE
- **WHEN** 共享缓存中已经存在其他包的 `LICENSE`
- **THEN** RustMusic 使用其包专属别名，不选用或覆盖其他包的 `LICENSE`
