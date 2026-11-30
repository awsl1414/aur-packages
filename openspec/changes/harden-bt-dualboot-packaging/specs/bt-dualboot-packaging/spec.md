# Spec Delta

## Purpose

规定 `bt-dualboot-ng` 的可选提权依赖与命令文档、可离线执行的打包检查，以及对应发布元数据的可验证契约。

## ADDED Requirements

### Requirement: 自动提权依赖可选

包 SHALL 在 `optdepends` 中声明 `sudo` 仅用于非 root 自动提权，不改变权限行为或将它改为必需依赖。

#### Scenario: 检查依赖元数据
- **WHEN** 检查配方及生成的 `.SRCINFO`
- **THEN** 两者均将 `sudo` 标为非 root 自动提权的可选依赖，不列入 `depends`

### Requirement: 命令入口与文档

包 SHALL 保留 `/usr/bin/bt-dualboot` 并以包目录 README 说明实际命令与可选提权依赖，不新增安装钩子。

#### Scenario: 检查产物和包目录
- **WHEN** 查看包文件清单和包目录
- **THEN** 入口仍为 `/usr/bin/bt-dualboot`，README 取代未注册的 `.install` 文件，配方不声明安装钩子

### Requirement: 离线打包检查

启用测试的构建 SHALL 在临时隔离环境安装本次构建的 wheel，仅执行 `tests/domain/test_models.py`，且测试新增依赖仅为 `python-pytest`。

#### Scenario: 无特权离线检查
- **WHEN** 在无网络、非 root、未挂载宿主蓝牙或 Windows 数据的构建环境中执行检查，且源码及构建依赖已备齐
- **THEN** 检查不运行 CLI、不读取真实蓝牙或 Windows 数据，不安装宿主机依赖，测试失败则打包失败

### Requirement: 发布元数据同步

本次修订 SHALL 保持锁定的 2.1.2 sdist、`b2sums` 及 MIT 声明和许可证安装路径，并递增 `pkgrel`、同步 `.SRCINFO`。

#### Scenario: 核对修订后的包
- **WHEN** 重新生成 `.SRCINFO` 并检查包文件清单
- **THEN** 生成内容与提交文件一致，`pkgver` 不变、`pkgrel` 递增，许可证仍位于 `/usr/share/licenses/bt-dualboot-ng/LICENSE`
