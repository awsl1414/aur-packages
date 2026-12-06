# Design

## Context

`aur-metadata` 在国内，`aur-auto-update` 在 GitHub Actions。现状是校验和只在客户端算：`PackageUpdater._get_checksums`
按 `download_urls`（缺失回退 `urls`）用 aria2c 下载各架构安装包，`calculate_file_hash` 计算生效算法
的校验和。对国内上游，这一步是境外下载，耗时和失败面都最大。metadata 侧的 `PackageService` 已按包
下载安装包头部（`fetch_head`）提取版本，有现成的下载通道，但没有「整包下载并计算」的能力。

## Goals / Non-Goals

**Goals:** 计算位置可按包选择；一处开关；同一快照的 version/urls/hashes 对应；计算失败不连累版本；
版本前进路径取到服务端值后不再下载。

**Non-Goals:** 不做跨机器的文件缓存或 CDN 加速；不改写 `packages/*/PKGBUILD`；不改变现有算法的字段
派生规则；不为 VCS 包引入校验和（VCS 源约定 `SKIP`）。

## Decisions

1. **开关放在 `packages.toml` 的包级字段 `compute_hashes`。** 计算位置取决于上游在哪、文件多大，
   天然逐包不同；`config.yaml` 是更新工具的单文件配置，在那里加开关会让同一个决策分散在两个仓库文件里，
   违反「唯一真相源」。服务端是唯一决定何时下载的一方，开关也归它。
2. **一次下载算全部算法，存 `{arch: {algo: hex}}`。** 客户端生效算法可由全局默认与包级覆盖决定，
   服务端若只算一种，配置变更后客户端就取不到值、必须回退，失去分流意义。一次读取的边际成本只有
   三次哈希；存储与响应多两个字符串可忽略。
3. **`hashes` 与 `urls` 同快照、同刷新。** 复用 `persist_version` 的「版本未变复用行、刷新字段」路径，
   把 `hashes` 与 `urls` 一起刷新。滚动发布会在版本号不变时覆盖同名文件，快照里的 `hashes` 因此
   每轮都要重算，不能沿用上一轮的结果。
4. **计算走整包流式下载，不以 `fetch_head` 复用。** 校验和必须覆盖完整文件，头部字节不够；下载失败
   按架构降级为缺值，不落 failed 审计行，因为版本域已成功。哈希对象按响应头选择原始字节或解码后
   字节，且显式请求 `identity`：makepkg 与 aria2c 落盘的是原始文件，校验和必须对得上。
5. **响应字段可选、缺省 `null`。** `PackageInfo.hashes: dict[str, dict[str, str]] | None = None`
   是增量字段，未开启的包返回 `null`，老消费方解析不受影响；这也自然表达「本响应不含校验和」。
6. **客户端取用优先、缺失回退，二者共用同一写入口。** `_get_checksums` 先按生效算法从 `hashes` 取值，
   对缺失架构才下载；下载与本地完整性校验的现有语义（缺任一写路径架构即整体放弃）只作用于回退的架构。
   版本前进且服务端全覆盖时完全不下载，部分覆盖时只为缺失部分付费。
7. **GitHub 回退路径不携带 `hashes`。** `ParsedPackage` 新增 `hashes` 字段，GitHub 解析构造时留空，
   语义是「这条结果没有服务端校验和」，客户端自然回退下载，不做来源混合。
8. **`packages` 表由 DB 承载开关。** `packages` 是运行时唯一来源，`compute_hashes` 随 seeder upsert 入库；
   `enabled` 是运行期运维字段的既有例外，`compute_hashes` 与定义字段一致、随配置覆盖。
9. **版本未变与版本降级两条路径强制本地下载（`skip_server_hashes`）。** 这两条路径的职责是核对上游
   **当前**文件，而 `hashes` 来自上一轮采集快照；上游在采集之后覆盖同名文件时快照看不出来，复用它
   会把过期校验和写进 PKGBUILD。代价是这两条路径仍要整包下载，分流只对版本前进生效。
10. **开关是查询返回 `hashes` 的前提。** 配置改回 false 后，下一轮采集到来前快照里仍有旧值；查询按
    `entry.compute_hashes` 决定是否返回，保证对外语义与配置一致，也避免消费方拿过期值跳过下载。

## Risks / Trade-offs

- 服务端为此承担带宽：开启的包每轮采集都整包下载。缓解手段是逐包开关与采集周期，不做额外缓存。
- 下载发生在采集任务内，会拉长单包采集时长；`max_running_jobs=1` 已限制同包并发，跨包由调度器并发
  执行，不改变排队模型。
- 两侧算法集合必须一致；以共用枚举值对齐，新增算法时两处同步。

## Migration Plan

- schema 采用既有「删库重建」：新增 `packages.compute_hashes`、`package_versions.hashes`，删数据文件重启。
- 未开启的包行为不变；默认 false，无需迁移配置。
- 客户端对没有 `hashes` 的响应保持现有下载路径，先升客户端或先升服务端都安全。
