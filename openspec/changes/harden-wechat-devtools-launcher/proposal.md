# Proposal

## Why

微信开发者工具 GUI 启动器不支持用户 flags，并把 `.build_time` 比较出错误当作版本变化。隔离测试已复现上游标记缺失时先删缓存、随后启动失败。

## What Changes

- GUI 读取 XDG 配置目录中的 `wechat-devtools-linux-flags.conf`，逐行按字面值传参；在包 README 说明用法。
- 仅在确认构建标记变更且新标记准备成功后清理缓存；比较或复制失败时保留缓存并停止启动。
- 同一配置的标记更新串行执行；CLI 的 GUI 交接也走公开 GUI wrapper，普通 CLI Node bootstrap 不变。
- 保留 GUI 和 CLI 两个入口、安装路径、APPDATA/XDG 布局及上游捆绑 Electron；不涉及其他包。

## Capabilities

### New Capabilities

- `wechat-devtools-gui-launcher`：GUI 用户参数和版本相关缓存的启动契约。

### Modified Capabilities

无。

## Impact

实施只涉及 `packages/wechat-devtools-linux/` 的 GUI wrapper、README、PKGBUILD 的 `pkgrel` 和 GUI 源 `b2sums`、以及 `.SRCINFO`；包名、上游 `pkgver`、源地址不变；新增提供 `flock` 的 `util-linux` 直接依赖。不改 `config.yaml`、metadata API、自动更新策略或 CLI。未配置 flags 时仍无额外参数，无需迁移。
