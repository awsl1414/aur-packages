# Proposal

## Why

`bt-dualboot-ng` 未声明自动提权的可选依赖，未注册的安装提示也无法告知用户实际命令。当前锁定的 2.1.2 源码包已包含可安全运行的领域模型测试，但打包未执行测试。

## What Changes

- 声明 `sudo` 为非 root 自动提权的可选依赖；以包目录 README 说明命令和可选依赖，删除未注册的 `.install`，不新增安装钩子。
- 默认打包检查在独立临时环境安装本次构建的 wheel 并执行已核实的无特权领域模型测试子集。
- 保持 2.1.2 源、校验和及 MIT 许可证声明和安装路径，递增 `pkgrel` 并同步 `.SRCINFO`。

## Capabilities

### New Capabilities
- `bt-dualboot-packaging`: `bt-dualboot-ng` 的可选依赖、入口文档、打包检查与发布元数据契约。

### Modified Capabilities

## Impact

仅影响 `packages/bt-dualboot-ng/` 的 PKGBUILD、`.SRCINFO` 与包目录文档；无破坏性变更，包名、CLI 入口及权限行为不变。不修改 `config.yaml`、元数据配置或其对外契约，不自动安装或发布。
