# 设计

## 决策：版本号写入 `pyproject.toml`，不用 git tag 作为真相源

两种可选的真值载体：

| 载体 | 优点 | 代价 |
| --- | --- | --- |
| `pyproject.toml` 的 `version` | `importlib.metadata` 直接可读；`uv lock` 天然校验一致 | 需要 CI 提交回 dev |
| git tag | 与代码提交解耦 | 构建时要把 tag 注入包元数据，多一步重写，且 `importlib.metadata` 读到的值依赖构建产物是否被正确改写 |

选 `pyproject.toml`：`cli._app_version` 通过 `importlib.metadata` 读它，FastAPI
的 `/docs` 与 `/openapi.json` 直接暴露；若真相源放在 tag，这条链路要在 Docker
构建阶段额外注入，失败模式更隐蔽。

代价是发版会产生一个由 bot 提交的 commit。这可以接受：该 commit 只改版本号与
lock，diff 极小，且 tag 打在同一个 commit 上，`git describe` 语义正确。

## 决策：发版与 dev 构建拆成两个 workflow

原 `publish-metadata-image.yml` 用「版本号是否已发布」来决定打正式 tag 还是 dev
tag。这个判断使 CI 的职责依赖人工是否恰好改了版本号，且失败时静默降级。

拆开后职责单一：

- `publish-metadata-image.yml`：dev 推送 → `dev`、`dev-<sha>`，永不碰 `latest`
- `release-metadata.yml`：手动触发 → 递增版本 → `v<版本>`、`latest`

## 决策：发版前拒绝已存在的版本

即使 CI 自己递增版本，仍有并发或人工干预导致目标版本已存在的可能（例如从别的
分支合并了一个用过该版本号的提交）。写入提交与 tag 之前先查两个镜像仓库，任一
返回 200 即失败。

只把 200 视为「已存在」，网络错误按「不存在」处理：宁可让发版失败在后续构建
阶段，也不要因查询抖动而误判。

## 并发

两个 workflow 的 `concurrency` group 不同，可同时运行。发版 workflow 内部
`cancel-in-progress: false`：一次发版中途被打断会留下已提交的版本号而镜像未发布，
下一次发版应当等它跑完而不是抢占。

## 遗留的 1.0.6

`release/aur-metadata-v1.0.6` 分支上有一个只含版本号与 lock 的提交，其
`packages.toml` 仍是旧内容（包含已从 dev 删除的 wechat-devtools 采集）。
该分支是历史发布线的残留，MUST NOT 合并回 dev：合并会把 dev 上已移除的采集项
复活。本次发版直接使用 `1.0.7` 跨过它，分支保留不动，由维护者决定何时删除。

## 风险

- bot 提交需要 `contents: write`；仓库若开启分支保护，需允许 GitHub Actions 推送
- 发版 workflow 一次跑完测试 + 双架构构建，耗时较长；中断后重跑会因版本号已
  提交而得到「版本已存在」的失败——这是预期行为，应改用更高递增类型
