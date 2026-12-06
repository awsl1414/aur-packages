# Tasks

## 1. 配置与服务端数据

- [x] 1.1 `configs/packages.toml` 新增可选 `compute_hashes`（默认 false），`load_packages` 校验类型并透传；
      `packages` 表新增同名列，seeder 按定义字段 upsert
- [x] 1.2 schema 与 ORM：`package_versions` 新增 `hashes`（JSON，可空）；`v_latest_versions` 带出该列
- [x] 1.3 `PackageInfo` 新增可选 `hashes: dict[str, dict[str, str]] | None = None`；查询接口带出快照值
- [x] 1.4 `PackageInfo` 新增 `hashes_expected: bool`，由 `entry.compute_hashes` 投影；
      `docs/api.md` 补字段说明与示例（只描述「本服务是否承诺提供校验和」，不写 server/client）

## 2. 服务端计算

- [x] 2.1 采集路径：`compute_hashes` 为真的包下载各架构安装包，一次读出 `b2`/`sha512`/`sha256`
- [x] 2.2 计算失败按架构降级（记日志、不落 failed 行）；版本未变时同样重算并随快照刷新 `hashes`
- [x] 2.3 客户端取用：`ParsedPackage` 新增 `hashes`；`_get_checksums` 先取生效算法、只为缺失架构下载；
      GitHub 回退不携带 `hashes`
- [x] 2.4 删除 `skip_server_hashes` 参数及其两处调用（版本未变、版本降级），三条版本路径统一
      「有值即用」；版本降级不再下载，直接以快照值判定上游文件是否变化
- [x] 2.5 `ParsedPackage` 解析 `hashes_expected`（缺省 `false`）；当其为 `true` 且需要回退下载时，
      记 WARNING 指明缺失架构，`false` 不告警

## 3. 测试

- [x] 3.1 metadata：开启/未开启两路径的采集落库、三算法一致、版本未变刷新、单架构失败降级、查询响应形状
- [x] 3.2 auto-update：生效算法命中时不下载、缺失时回退、部分架构混合，PKGBUILD 文本断言
- [x] 3.3 离线夹具：`FakeFetcher.fetch_hashes` 按 URL 供值并计数，不触网
- [x] 3.4 三条版本路径命中服务端值均不下载：版本未变时哈希一致不改写、哈希不同自增 `pkgrel`；
      版本降级只验证不改写
- [x] 3.5 `hashes_expected=true` 回退记 WARNING、`false` 与字段缺失不告警；metadata 侧断言
      响应 `hashes_expected` 与 `compute_hashes` 一致

## 4. 文档与验证

- [x] 4.1 同步 `projects/aur-metadata/README.md`、`docs/api.md`、`configs/packages.toml` 头注释、
      `projects/aur-auto-update/README.md`、`docs/adding-a-package.md`、`docs/packaging-guide.md`、
      `docs/troubleshooting.md`、`.rulesync/rules/aur-metadata.md`、`.rulesync/rules/overview.md`、
      `.rulesync/skills/aur-package-onboarding/SKILL.md`（并 `rulesync generate`）、根 `README.md`
- [x] 4.2 `uv run ruff check projects/`、`uv run ty check projects/`；两成员 pytest 全通过
      （metadata 300 项、auto-update 213 项）
- [ ] 4.3 真实链路：在 sheng 上为一个国内上游包开启 `compute_hashes`，确认响应 `hashes` 与本地计算一致，
      GitHub Actions 一次运行不再下载该包

验证记录：

- 2026-12-07 合入 `dev` 后复验（含审查工位的补测）：
  aur-metadata 302 passed、aur-auto-update 225 passed；`ruff check`、`ty check`、
  `openspec validate --all --strict`（15/15）均通过；`grep -rn "skip_server_hashes" projects/ docs/`
  与 `grep -rn "hash_source" projects/ docs/` 均无命中。
- 4.3 未执行：需要先部署新版 aur-metadata 镜像并把目标包挂上真实上游后回放，属部署操作，待授权。
  部署前注意 schema 变更：`packages.compute_hashes` 与 `package_versions.hashes` 为新增列，
  按既有约定删 `data/aur_packages.db` 后重启即可（采集结果由定时任务再生）。
- 代码审查后的修正（2026-12-06）：
  - `fetch_hashes` 显式请求 `Accept-Encoding: identity`；服务端仍压缩时改用 `aiter_raw`，
    避免把解压后的字节当成文件校验和（`aiter_bytes` 会解压）。
  - `_read_info` 以 `entry.compute_hashes` 为返回 `hashes` 的前置条件：开关关闭后旧快照残留值
    不再返回，查询即可表达「本服务不计算」。
  - 单架构 `fetch_hashes` 异常（如上游 URL 畸形触发 `InvalidURL`）按架构降级，不把整包采集判为失败。
  - 同版本检测与版本降级两条路径新增 `skip_server_hashes=True`，强制本地下载：它们要核对上游
    **当前**文件，而 `hashes` 是上一轮采集快照，上游在采集后被覆盖时看不出来。
  - 补测试：传输编码（identity / 服务端强制 gzip）、重试时重建哈希对象、开关关闭后隐藏残留 hashes、
    resolve 抛异常按架构降级、`verify_only` 三种组合、`skip_server_hashes` 强制下载。
  - **2026-12-07 产品逻辑纠正（推翻上一条）：** 删除 `skip_server_hashes`，三条版本路径统一
    「有值即用、无值下载」；新增响应字段 `hashes_expected`（布尔，非 server/client 枚举）供客户端
    区分「按设计本地计算」与「服务端应给未给」，后者回退时记 WARNING。理由：快照 hash 与同快照
    version/urls 绑定且每轮重算，采用它与同轮下载结果在判定上等价；强制下载会让境外 CI 白白承担
    本可避免的下载，并把签名链接过期这类服务端故障伪装成下载失败。代价（滚动覆盖发现延迟）记入
    design 的 Risks。`skip_server_hashes` 相关测试同步改为「命中即不下载」。
  - **文档优先：** 实施第一步先改 `docs/api.md` 的 `hashes`/`hashes_expected` 段，并把
    `docs/troubleshooting.md`、`docs/adding-a-package.md`、两个 README 里重复的「版本未变仍下载」
    说明合并为单一权威段落，其余改为指针，再动代码。
