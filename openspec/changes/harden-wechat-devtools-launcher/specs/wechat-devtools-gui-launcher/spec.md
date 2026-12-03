# Spec Delta

## Purpose

为微信开发者工具的 GUI 入口定义用户参数和构建缓存的行为，避免启动器误解参数或在无法确认构建变化时删除用户的现有缓存。

## ADDED Requirements

### Requirement: GUI 用户参数按行传递

GUI 启动器 SHALL 从 `${XDG_CONFIG_HOME:-$HOME/.config}/wechat-devtools-linux-flags.conf` 读取用户参数，并按文件顺序将每个非空白、非注释行作为一个字面参数置于 `resources/app` 之后、调用参数之前。

#### Scenario: 保留字面参数
- **WHEN** 配置含空白行、首个非空白字符为 `#` 的注释、含空格或 shell 元字符的参数，以及不带换行的最后一条参数，且调用方也提供参数
- **THEN** 跳过空白和注释，其他行完整传递，不执行 shell 解析或展开，调用参数原样追加

#### Scenario: 无用户参数
- **WHEN** 配置不存在、为空或只有空白和注释
- **THEN** 不额外传递空参数

#### Scenario: 使用默认配置目录
- **WHEN** `XDG_CONFIG_HOME` 未设置或为空
- **THEN** 从 `$HOME/.config` 查找配置文件

### Requirement: 构建标记控制缓存失效

GUI 启动器 SHALL 只在确认现有 `.build_time` 与上游不同且成功准备新标记后才删除现有三个缓存目录；读取、比较或准备失败时不得删除缓存或启动应用。

#### Scenario: 标记变化
- **WHEN** 两个构建标记可比较、内容不同且新标记准备成功
- **THEN** 清理 `$APPDATA/WeappCache`、`$APPDATA/WeappVendor` 和 `${XDG_CONFIG_HOME:-$HOME/.config}/wechat_devtools`，更新本地标记后启动

#### Scenario: 首次写入
- **WHEN** 没有本地标记且上游标记可成功复制
- **THEN** 写入标记并启动，不清理缓存

#### Scenario: 相同标记
- **WHEN** 两个标记内容相同
- **THEN** 不重写标记、不清理缓存，继续启动

#### Scenario: 上游标记或文件操作异常
- **WHEN** 上游标记缺失、比较发生 I/O 错误或复制新标记失败
- **THEN** 保留三个缓存目录及任何现有标记，非零退出且不启动应用

#### Scenario: 同一配置并发启动
- **WHEN** 同一配置下两个 GUI 启动同时遇到旧构建标记
- **THEN** 从比较到写入标记串行执行，同一构建最多清理一次；启动后的应用不继续持有锁

### Requirement: 保持现有启动入口

启动修复 SHALL 保持现有入口、APPDATA/XDG 布局、安装路径和捆绑 Electron。

#### Scenario: CLI 与 GUI 独立
- **WHEN** 用户配置 GUI flags 并经原有 CLI 入口调用工具
- **THEN** 普通 CLI 调用保留 Node bootstrap，不读取或注入 GUI flags

#### Scenario: CLI 启动尚未运行的 GUI
- **WHEN** CLI 经捆绑的 `bin/wechat-devtools` 拉起 GUI
- **THEN** 与公开 GUI 入口使用同一启动器，保留交接参数和环境，应用相同的 flags 和缓存规则，使用捆绑 Electron 且不默认添加 `--no-sandbox`
