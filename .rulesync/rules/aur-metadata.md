---
root: false
targets: ["claudecode", "agentsmd", "antigravity-cli"]
description: "aur-metadata 成员约定（进入 projects/aur-metadata 时加载）"
globs: ["projects/aur-metadata/**"]
agentsmd:
  subprojectPath: "projects/aur-metadata"
---

# aur-metadata 成员约定

服务定位：为 aur-auto-update 提供应用版本、下载链接与可选校验和。FastAPI + Tortoise ORM（SQLite）+ APScheduler，
包配置以 SQLite `packages` 表为运行时唯一来源，每包独立 task 定时采集版本落库。查询接口只读快照、
不触发采集。校验和默认由 aur-auto-update 下载后本地计算；`packages.toml` 声明 `compute_hashes = true`
的包改由本服务在采集时下载并计算，随 API 返回。

## 目录结构

```
src/aur_metadata/
├── cli.py          # create_app 工厂 + main()（--config/--packages/--host/--port/--prune/--dry-run + debug-extract/healthcheck/migrate）
├── config.py       # TOML 配置加载（dataclass，构造函数注入，无模块级单例）
├── db/             # Tortoise 初始化 + schema.sql（importlib.resources 加载）
├── models/         # ORM 模型（字段须与 db/schema.sql 手工对齐）
├── fetcher.py      # httpx 封装：重试/限流/GitHub token
├── parsers/        # 解析器（BaseParser(app_config) 注入；registry 注册 parser_type）
├── services/       # package_service / schedule_service / package_seeder / config_migrator / registry_loader
├── api/            # FastAPI 路由（deps.py + v1/packages.py）
└── constants/ utils/
```

## 关键约束

- 运行配置经构造函数显式注入（`AppConfig`/`HttpConfig`/`QQConfig`），禁止模块级读配置、禁止 import 副作用
- 配置路径解析优先级：`--config` 参数 > `APP_CONFIG` 环境变量 > 默认搜索（成员 `configs/config.toml` → 仓库根同路径）；
  配置内相对路径（如 `sqlite_path`）以命中的配置文件所在目录为基准
- `configs/packages.toml` 的 `[packages.parser_config]` 子表头按 TOML 语义绑定最近一个 `[[packages]]`，
  中间插入新条目会静默挂错包
- **schema 演进采用删库重建**：采集结果可由定时任务再生，升级 schema 时删数据文件重启即可；
  改 `db/schema.sql` 时必须同步对齐 `models/` 的 ORM 字段
- Docker 构建**上下文必须是仓库根**（Dockerfile 需 COPY 根 `uv.lock` 与各成员 pyproject）：
  `docker build -f projects/aur-metadata/Dockerfile .`；成员目录内直接 `docker build .` 会失败
- 数据目录挂载宿主 `./data`：rootful Docker 由入口脚本改属主后降权；rootless Docker/podman
  无 `CAP_CHOWN`，需先 `chmod 0777 ./data`。修改入口脚本必须保留这条判断，否则退化为无限重启
- 升 `pyproject.toml` 版本后必须 `uv lock`（CI 的 `--locked` 会校验），版本进入 FastAPI `/docs` 与镜像 tag
- **校验和计算位置只有一个开关**：`configs/packages.toml` 的包级 `compute_hashes`，`config.yaml` 不设对应项。
  未开启的包不下载安装包体；开启的包每次采集都重新计算并随快照刷新 `hashes`（版本未变也刷新，否则滚动发布的
  同名文件会让校验和过期）。计算失败不连坐版本采集，缺失的架构由消费方回退下载计算；响应另带
  `hashes_expected`（由同一开关投影）供消费方区分按设计本地计算与服务端应给未给
- **新增包按渠道定默认值**：获取渠道是 GitHub Releases 或 PyPI 时写 `compute_hashes = false`
  （上游与 CI 同在境外，下载更快）；其他渠道默认先问用户在哪一侧计算，不自行决定

## 对外契约

`GET /api/v1/packages`、`GET /api/v1/packages/{name}`、`POST /api/v1/packages/reload`、`refresh`
的路径、响应字段（`version`/`urls`/`download_urls`/`hashes`/`hashes_expected`）、业务码与字段语义属于对外契约，
契约文本在 `docs/api.md`。改这些位置属破坏性变更，须走 specs 并写迁移方式；
仅改内部结构、日志、采集实现不属于契约变更。

## 包更新测试必须离线 mock（metadata 与 auto-update 两侧）

验证包的版本/URL 采集与 PKGBUILD 改写一律走离线夹具，不请求真实上游（网络不稳、
上游变更会让测试假失败）。夹具优先用抓取的真实响应，不用手写占位数据。

**aur-metadata 侧**（`tests/test_collect_pipeline.py`）：

- 新增或修改包后，在 `_SOURCES` 补一项：上游响应存 `tests/fixtures/`（真实抓取，
  不加时间戳/裁剪成假数据），写清期望的版本与各架构 URL。
- 该测试从仓库真实 `configs/packages.toml` 取包定义、经 `get_parser` 构造解析器、
  用 `FakeFetcher` 喂夹具跑完整采集落库链路；规则写错或子表挂错包都会在此暴露。
- 版本从安装包头部提取的包（qq / zcode），把真实 deb 的前若干 KB 存成 fixture
  （`.bin`）；无法下载真实安装包时（如 QQ 需签名）用 `build_deb` 合成等价结构。
- 需要签名/鉴权 RPC 的包（QQ）用 `httpx.MockTransport` 替换 `httpx.AsyncClient`。
- `test_every_package_has_offline_coverage` 会在新增包漏补夹具时失败。
- 仅解析规则层的断言放 `tests/test_rule_parser.py`；不要在测试里手抄 `packages.toml`
  的规则，否则 TOML 改动不会让测试失败。

**aur-auto-update 侧**（`tests/test_package_updater_flow.py`）：

- 覆盖非 VCS 包的完整 `update_package` 链路：metadata 响应 → 下载 → 计算校验和 →
  改写 pkgver/pkgrel/source_<arch>/sums，断言 PKGBUILD 实际文本。
- 只桩掉外部副作用：metadata 请求（`_FakeFetcher`）、aria2c 下载（`_FakeDownloader`）；
  校验和用真实 `calculate_file_hash` 对桩写入的字节计算，不手写常量。
- 输入用固定的最小 PKGBUILD，不读仓库当前 `packages/*/PKGBUILD`（避免断言随上游
  版本漂移）；包与真实配置的一致性由 metadata 侧测试负责。
- 失败路径（metadata 失败、下载失败、PKGBUILD 缺失）必须断言 PKGBUILD 未被写坏。

## 开发命令

```bash
uv run aur-metadata            # 本成员目录内启动服务
uv run pytest                  # 本成员测试（须在成员目录内执行）
```
