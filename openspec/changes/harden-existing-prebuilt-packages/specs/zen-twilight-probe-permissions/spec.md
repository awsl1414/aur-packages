# Spec Delta

## Purpose

限定 Zen Twilight 包中图形探针的权限，使打包不会给上游探测程序赋予额外特权，并保持浏览器正常的启动入口。

## ADDED Requirements

### Requirement: 图形探针使用普通权限
Zen Twilight 软件包归档中的 `glxtest` 和 `vaapitest` SHALL 保留普通读写执行权限，不带 setuid、setgid 或 sticky 位。

#### Scenario: 上游提供一个或两个探针
- **WHEN** 任一架构的上游资产包含 `glxtest` 或 `vaapitest`
- **THEN** 归档内对应探针的普通权限与上游一致，且没有特殊权限位

#### Scenario: 上游省略探针
- **WHEN** 任一架构的上游资产未包含这两个探针
- **THEN** 包可正常生成，不因探针缺失失败，也不新增探针或改变现有 launcher 和 desktop 入口
