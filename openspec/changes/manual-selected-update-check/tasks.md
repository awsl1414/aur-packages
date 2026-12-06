# Tasks

## 1. 输入与校验

- [x] 1.1 `update-packages.yml`：手动触发新增可选输入 `packages`（逗号或空格分隔，留空为全部启用包）
- [x] 1.2 更新作业新增校验步骤：`ConfigLoader` 解析配置键与目录名，未知/禁用/PKGBUILD 缺失直接失败并列出可用包名
- [x] 1.3 校验输出配置键列表与「目录 → 配置键」映射，供更新与变更探测使用

## 2. 流程

- [x] 2.1 更新步骤在指定包时传 `-p`，留空时保持全量
- [x] 2.2 指定包时失败包排除逻辑按配置键判定（包名与目录名不同也要正确排除）
- [x] 2.3 变更探测在指定包时只扫描选中目录；留空时扫描全部目录
- [x] 2.4 推送判定保持不变：三条触发路径都推送有更新或需首次发布的包
- [x] 2.5 并发组共用 `update-packages`，`cancel-in-progress` 仅对定时触发开启

## 3. 验证

- [x] 3.1 校验脚本对真实 `config.yaml` 实跑：配置键、目录名、未知名、禁用包、名称不一致的包各一条
- [x] 3.2 变更探测脚本从 YAML 提取后本地实跑：选中集合部分无更新、部分失败、残留改动不被提交
- [x] 3.3 `actionlint` 无新增问题（既有两条 SC2129 风格提示保持原样）
- [x] 3.4 `npx @fission-ai/openspec@latest validate --all --strict` 通过
- [ ] 3.5 推送后在真实运行中确认：手动指定包只更新这些包，且有更新时照常推送 AUR

## 4. 文档

- [x] 4.1 `README.md` 与 `docs/troubleshooting.md` 补充手动按包检查的用法与失败语义

验证记录：`actionlint` v1.7.12 对 `.github/workflows/*.yml` 无新增问题（仅两条既有 SC2129 风格提示，
`-shellcheck=` 下 exit 0）；OpenSpec 14 项全部 `--strict` 通过。校验脚本对真实 `config.yaml`
实跑：`rustmusic`、`navicat17-premium-zh-cn`/`zen-browser`/`linuxqq-nt`（后两者为目录名）均能解析，
未知包名与空输入 exit 1 并列出可用包名；失败名到目录映射验证 `navicat → navicat17-premium-zh-cn`、
`zen-browser → zen-browser-twilight-bin`。变更探测的四类场景在临时 git 仓库中实跑（选中包部分无更新、
失败表排除、未选中包残留改动不进入结果、留空扫描全部目录）。本机无法真实触发 Actions，3.5 待推送后确认。

> 修订记录（2026-12-06）：初版让指定包的手动运行跳过 `push-to-aur`，与「有更新就推送」的既有契约
> 冲突，且会让 AUR 上尚不存在的新包失去首次发布判定（该判定只在推送前的探测里）。已撤回：三条
> 触发路径共用同一推送判定，指定包只收窄扫描与提交范围。
