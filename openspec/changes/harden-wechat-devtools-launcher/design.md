# Design

## Context

`wechat-devtools.sh` 已计算 XDG 配置根及 APPDATA，并在调用上游 Electron 前管理 `.build_time`；CLI 有独立 wrapper。见 `proposal.md`。

## Goals / Non-Goals

- 只在 GUI wrapper 内加载 flags，并在清理前检测比较和复制错误。
- 不重构两个入口、不迁移目录、不切换 Electron，不改变沙箱或上游文件。

## Decisions

- 用 `IFS= read -r` 和数组保留行的字面值，额外处理末行无换行；用引号展开数组，不用 `eval`、单词分割或空输出会引入空参数的 here-string。沿用 GUI 已解析的 `DATA_DIR`，保留原 `resources/app` 位置和调用参数顺序。
- 区分 `cmp` 的 0、1 和其他状态，保留错误诊断；不要对命令求反后再读取状态。相等不写；不同或首次启动时，先在 APPDATA 下创建临时文件并复制上游标记。若准备失败立即退出并清理临时文件，不触碰缓存或旧标记。不同才清理原三处，成功后用同目录重命名提交标记；首次直接提交，不清理。相比先清理再复制，此顺序不会在比较或复制失败时丢弃缓存。

- 用 APPDATA 内固定锁文件和 `util-linux` 的 `flock` 包住标记检查至提交；锁文件不可删除重建，否则等待者可能锁住不同 inode。失败退出时自动释放；成功时显式关闭锁文件描述符，Electron 不继承。
- 同版上游 CLI 在 `js/common/cli/index.js` 中通过 `WECHAT_DEVTOOLS_DIR` 定位 `../bin/wechat-devtools`，将带 `--cli` 的 Electron spawn 重定向到该入口；spawn 环境已移除 `ELECTRON_RUN_AS_NODE`。打包时将内部入口替换为指向 `/usr/bin/wechat-devtools` 的 symlink，避免维护第二套 GUI 逻辑。保留公开 CLI wrapper、`bin/node` 和启动环境。

## Risks / Trade-offs

- 清理和提交标记不是事务：清理中途失败或重命名失败无法恢复已删除的目录。操作失败应非零退出、不启动，不承诺回滚，也不扩大删除范围。
- stub 能证明参数边界和文件操作；本地打包能证明产物结构，但都不能证明真实 GUI 启动或宿主机的沙箱可用性。

## Migration Plan

不迁移现有配置。发布准备只递增同版 `pkgrel`，同步 GUI 源 BLAKE2b 和 `.SRCINFO`；本次不安装包、不发布。
