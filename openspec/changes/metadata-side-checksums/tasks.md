# Tasks

## 1. 配置与服务端数据

- [x] 1.1 `configs/packages.toml` 新增可选 `compute_hashes`（默认 false），`load_packages` 校验类型并透传；
      `packages` 表新增同名列，seeder 按定义字段 upsert
- [x] 1.2 schema 与 ORM：`package_versions` 新增 `hashes`（JSON，可空）；`v_latest_versions` 带出该列
- [x] 1.3 `PackageInfo` 新增可选 `hashes: dict[str, dict[str, str]] | None = None`；查询接口带出快照值

## 2. 服务端计算

- [x] 2.1 采集路径：`compute_hashes` 为真的包下载各架构安装包，一次读出 `b2`/`sha512`/`sha256`
- [x] 2.2 计算失败按架构降级（记日志、不落 failed 行）；版本未变时同样重算并随快照刷新 `hashes`
- [x] 2.3 客户端取用：`ParsedPackage` 新增 `hashes`；`_get_checksums` 先取生效算法、只为缺失架构下载；
      GitHub 回退不携带 `hashes`

## 3. 测试

- [x] 3.1 metadata：开启/未开启两路径的采集落库、三算法一致、版本未变刷新、单架构失败降级、查询响应形状
- [x] 3.2 auto-update：生效算法命中时不下载、缺失时回退、部分架构混合，PKGBUILD 文本断言
- [x] 3.3 离线夹具：`FakeFetcher.fetch_hashes` 按 URL 供值并计数，不触网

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

- 2026-12-06 本机 `uv run --no-sync pytest`：aur-metadata 300 passed、aur-auto-update 213 passed；
  `uv run --no-sync ruff check projects/`、`uv run --no-sync ty check projects/` 均通过。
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
