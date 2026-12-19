# aur-metadata

> AUR 包元数据服务：追踪上游版本与下载链接，供 [aur-auto-update](../aur-auto-update/) 查询

[![Python](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/)

## 简介

`aur-metadata` 是本 monorepo 的服务端成员，负责获取应用版本、下载链接与可选校验和，供 `aur-auto-update` 在更新 PKGBUILD 时调用。

支持定时采集各包版本与下载链接并落库 SQLite；查询接口只读快照、不触发采集（鉴权类源仅实时签名 RPC 生成可直接下载链接，失败降级）。每包由独立 task 定时采集，迟到任务不丢弃；快照新鲜度由采集周期保证。

### 校验和计算位置

`configs/packages.toml` 的包级 `compute_hashes`（默认 false）是唯一开关，`config.yaml` 不设对应项。
声明为 true 的包在采集时下载各架构安装包并计算校验和，随快照经 API 的 `hashes` 字段返回；
未声明的包只采集版本与链接，校验和由 `aur-auto-update` 下载后本地计算。字段语义、新鲜度
与消费方取数规则见 [docs/api.md](docs/api.md) 的 `hashes` / `hashes_expected`。

## 技术栈

- Python 3.13+ / uv
- FastAPI（Web 服务）
- Tortoise ORM（数据持久化，SQLite）
- APScheduler（定时采集调度）

## 使用

```bash
# 仓库根或本成员目录内执行均可（默认配置路径自动搜索）
uv run aur-metadata                                       # 本成员目录内
uv run --package aur-metadata aur-metadata                # 仓库根
uv run aur-metadata --config configs/config.docker.toml   # 指定配置
uv run aur-metadata --host 0.0.0.0 --port 9000            # 覆盖监听地址
uv run aur-metadata debug-extract navicat                 # 按包配置试提取版本（调试 packages.toml 规则用）
uv run aur-metadata migrate --dry-run                     # 预览 packages 表迁移与孤儿包清理计划
uv run aur-metadata migrate                               # 同步配置并软禁用孤儿包（保留历史）
uv run aur-metadata migrate --prune                       # 硬删除已从 packages.toml 移除的孤儿包
uv run aur-metadata healthcheck                           # 探测自身端口是否就绪（容器 HEALTHCHECK 用）
```

默认配置路径解析顺序：`--config` 参数 > 环境变量 `APP_CONFIG` > 依次探测
`configs/config.toml`（成员目录）与 `projects/aur-metadata/configs/config.toml`
（仓库根）。

服务启动后访问 `http://127.0.0.1:8000/docs` 查看交互式 API 文档，路由规范见 [docs/api.md](docs/api.md)。

## 配置文件

| 文件 | 用途 |
| ---- | ---- |
| `configs/config.toml` | 本地开发配置（监听地址、HTTP 参数、QQ 签名、数据库、调度器） |
| `configs/config.docker.toml` | 容器部署配置（`0.0.0.0` 监听 + 挂载目录内数据库路径） |
| `configs/packages.toml` | 包采集定义（`[[packages]]` 数组，启动时幂等同步进 DB） |

配置内的相对路径以配置文件所在目录为基准解析；环境变量 `APP_CONFIG`/`APP_PACKAGES`/`GITHUB_TOKEN` 可覆盖对应配置。

## Docker 部署

### 使用已发布镜像

镜像分两条线，由两个 workflow 各自负责：

| workflow | 触发 | 产出 tag |
| ---- | ---- | ---- |
| `publish-metadata-image.yml` | 推送 `dev` | `dev`、`dev-<短哈希>` |
| `release-metadata.yml` | 手动触发，选递增类型 | `v<版本号>`、`latest`、`dev` |

推 `dev` 只产出验证用标签，不会移动 `latest`。正式版本必须走发版 workflow。

发版会同时前移 `dev`：生产部署（如 sheng）固定拉 `dev` 标签，不改它会让那台
机器停在发布前的中间构建上。

### 版本号的唯一真相源

`projects/aur-metadata/pyproject.toml` 的 `version` 是唯一真相源，**由 CI 写入，
不要手改**。发版流程：

1. 在 Actions 里手动运行 `Release aur-metadata`，选择 `patch` / `minor` / `major`
2. CI 跑测试，按当前版本递增，写回 `pyproject.toml` 并 `uv lock`
3. CI 提交到 `dev`、打 git tag `aur-metadata-v<版本>`、构建推送镜像

发版前 CI 会检查目标版本在 Docker Hub 与 GHCR 是否已存在，存在即失败，不会
覆盖已发布的 tag。人只能决定「升哪一位」，不能决定具体版本号，也不会漏升
`uv.lock` 或漏打 tag。

```bash
docker pull awsl1414/aur-metadata:latest          # 最新发布版
docker pull awsl1414/aur-metadata:v1.0.3          # 锁定版本
docker pull awsl1414/aur-metadata:dev             # dev 分支最新构建
docker pull ghcr.io/awsl1414/aur-metadata:latest  # GitHub Container Registry
```

运行（数据落到当前目录的 `data/`，无需预先创建）：

```bash
docker run -d --name aur-metadata \
  -p 8000:8000 \
  -v "$PWD/configs/config.docker.toml:/app/configs/config.docker.toml:ro" \
  -v "$PWD/data:/app/data" \
  -e GITHUB_TOKEN=<token> \
  awsl1414/aur-metadata:latest
```

`GITHUB_TOKEN` 可省，但匿名调用 `api.github.com` 限流 60 次/时，`fetch_url`
指向 GitHub API 的包（见 `configs/packages.toml`）会频繁采集失败。

### 本地构建镜像

镜像以 **monorepo 仓库根为构建上下文**——Dockerfile 需要 COPY 根 `uv.lock` 与
各成员 `pyproject.toml` 才能完成 workspace 级 `--locked` 校验。因此必须从仓库
根构建，或显式指定上下文：

```bash
# 方式一：在仓库根执行
docker build -f projects/aur-metadata/Dockerfile -t aur-metadata .

# 方式二：在本成员目录内，显式指定上下文为仓库根
docker buildx build -f Dockerfile -t aur-metadata ../..

# 方式三：compose 已内置 context: ../..，在本成员目录内执行即可
docker compose build && docker compose up -d
```

国内网络拉取 `python:3.13-slim` 与 `ghcr.io/astral-sh/uv` 可能很慢或超时。可用
镜像加速服务替换基础镜像地址，本地构建验证时不必改 Dockerfile：

```bash
sed -e 's|^FROM python:|FROM <加速前缀>/library/python:|' \
    -e 's|ghcr.io/astral-sh/uv|<加速前缀>/astral-sh/uv|' \
    projects/aur-metadata/Dockerfile > /tmp/Dockerfile.fast
docker build -f /tmp/Dockerfile.fast -t aur-metadata .
```

注意：在本成员目录内直接 `docker build .` 会因上下文中没有根 `uv.lock` 而报
`COPY pyproject.toml uv.lock ./: no such file or directory`——这与 uv 会向上
查找 workspace 根不同，Docker 构建上下文完全由传入路径决定。

## 数据持久化

SQLite 落在宿主目录 `./data`。目录不用手动创建，权限要求取决于 Docker 的运行模式：

**schema 升级需删库重建**：表结构变更后删掉 `./data/aur_packages.db` 再启动，服务会用
`db/schema.sql` 重建；采集结果由定时任务再生，不需要迁移脚本。

**rootful Docker**：容器内的进程是 root，入口脚本会建目录、把属主改成运行用户
（uid 1000），再降权启动。宿主侧不需要任何操作。

**rootless Docker 或 podman**：容器拿不到 `CAP_CHOWN`，且容器 uid 会被映射成
宿主子 uid，无法修改宿主目录属主。需要先让目录可写：

```bash
mkdir -p data && chmod 0777 data
```

权限不满足时容器不会反复重启，而是打印上面需要的命令后退出。

## 开发

```bash
uv run pytest       # 运行测试（本成员目录内）
```

### 包采集测试（离线）

`tests/test_collect_pipeline.py` 对 `configs/packages.toml` 中每个包跑完整采集链路：
真实包定义 → `get_parser` → `FakeFetcher` 喂 `tests/fixtures/` 的真实上游响应 →
落库，全程不触网。新增或修改包后须在 `_SOURCES` 补一项夹具，否则
`test_every_package_has_offline_coverage` 失败。夹具优先用真实抓取的响应，不用手写
占位数据。

## 失败告警

`configs/config.toml` 的 `[notifications]` 段配置渠道后，采集失败会在落 `failed`
审计行之后推送一条告警。同一包的同一条错误在 `cooldown_seconds` 内只发一次，避免
连续失败刷屏。未配置渠道时采集照常进行，只是不告警。

启动日志给出告警可用性结论，之后的每条采集失败日志都写明本次是否告警：

| 日志 | 含义 |
| ---- | ---- |
| `失败告警已启用，可用渠道: …` | 至少一个渠道可用，采集失败时日志标注「已触发告警」 |
| `失败告警不可用：<原因>`（WARNING） | 配置了渠道但全部构造失败，按原因修正配置 |
| `失败告警未生效：<原因>` | 开关关闭或未配置渠道，采集失败时日志标注「未配置可用告警渠道，跳过告警」 |

原因与排查步骤见 `docs/troubleshooting.md` 的「配置了告警却收不到」。

```toml
[notifications]
enabled = true
cooldown_seconds = 1800

[[notifications.channels]]
type = "bark"
[notifications.channels.options]
group = "aur-metadata"
# device_key 用 AUR_NOTIFY_BARK_DEVICE_KEY 注入
```

凭证命名 `AUR_NOTIFY_<TYPE>_<FIELD>`，环境变量优先于配置文件。容器部署时通过
`-e` / compose 的 `environment` 注入，不要把密码写进镜像或仓库。渠道实现与新增
方式见 `projects/aur-notify/README.md`。
