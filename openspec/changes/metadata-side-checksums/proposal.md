# Proposal

## Why

`aur-metadata` 部署在国内，`aur-auto-update` 运行在 GitHub Actions（境外网络）。现状是校验和一律在
CI 里下载安装包计算：上游在国内的包，境外下载动辄数百 MB 且经常超时、404 或限速，一轮更新被拖长
甚至整包失败（如 qingjian 每次都要境外拉取）。而在国内部署的 metadata 服务拉同一文件要快得多。
已经有版本与 URL 两条在两侧分工的先例，校验和却只有一种位置。

## What Changes

- `configs/packages.toml` 的 `[[packages]]` 新增可选字段 `compute_hashes`（默认 false）：为真时由
  metadata 服务在采集时下载各架构安装包并计算校验和，随快照落库
- `GET /api/v1/packages/{name}` 响应新增可选字段 `hashes`（架构 → 算法 → 校验和）；未开启的包为 `null`
- 响应新增布尔 `hashes_expected`，由 `compute_hashes` 投影而来，供消费方区分「按设计由本地计算」
  与「服务端应提供却缺失」；不暴露 server/client 这类部署词汇，避免把实现细节写进对外契约
- 校验和每次采集都重新计算并随快照刷新，版本未变也刷新，与同快照的 `version`/`urls` 保持对应
- `aur-auto-update` 只要响应 `hashes` 含该包生效算法的值就无条件采用，不下载——版本前进、版本未变、
  版本降级三条路径一致；缺失（包未开启、该架构计算失败、响应只含别的算法）时才回退下载，
  且 `hashes_expected = true` 的回退按异常记 WARNING
- 计算失败不连坐版本采集：该架构缺 `hashes`，采集仍为成功
- 校验和计算位置只有 `compute_hashes` 一个开关，`config.yaml` 不新增对应配置项

## Capabilities

### New Capabilities

- `server-side-checksums`: `compute_hashes` 的语义、`hashes` 的数据形状与新鲜度、计算失败的降级规则

### Modified Capabilities

- `checksum-algorithm`: 校验和的来源从「一律由更新工具下载计算」扩展为「响应 `hashes` 有生效算法
  的值就无条件采用，缺失才本地下载」，对版本前进、未变、降级三条路径一致；并把 `hashes` 的值纳入
  算法选择约束

## Impact

- HTTP API 增量字段 `hashes` 与 `hashes_expected`，**非 BREAKING**：均为可选，现有消费方忽略未知
  字段即可，不受影响；后续实现变化（换计算位置、增加缺失原因等）以新增独立字段扩展，不改这两个字段语义
- `configs/packages.toml` 新增可选字段，默认值 false 保持现有行为，**非 BREAKING**
- `packages` 表新增 `compute_hashes` 列、`package_versions` 表新增 `hashes` 列，视图 `v_latest_versions`
  同步带出 `hashes`；按既有约定 schema 演进删库重建，无需迁移脚本
- 开关关闭后查询不再返回快照里的历史 `hashes`，避免消费方拿过期值跳过下载
- `aur-auto-update` 的取校验和路径改为「响应有值就用、无值才下载」，三条版本路径一致；删除
  `skip_server_hashes` 及其调用。CLI 参数、退出码与 `config.yaml` 结构不变
- 不涉及 `packages/*/PKGBUILD` 与已发布镜像 tag
- 计算位置切换后，同一包的校验和来源变化只影响下载耗时与失败面，不改变写入 PKGBUILD 的字段名与值域
