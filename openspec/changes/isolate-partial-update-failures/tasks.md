# Tasks

## 1. CLI 与汇总

- [x] 1.1 `UpdateSummary` 以成功包名列表为唯一事实来源，成功数由其派生
- [x] 1.2 `aur-auto-update` 新增 `--summary-file`，更新流程结束后写出 JSON；退出码不变
- [x] 1.3 更新结束时汇总列出失败包与原因

## 2. 工作流

- [x] 2.1 `update-packages.yml`：更新阶段区分「无汇总文件，整体中止」与「部分包失败，输出失败明细」
- [x] 2.2 `update-packages.yml`：探测阶段排除本轮失败的包
- [x] 2.3 `update-packages.yml`：提交作业只暂存成功生成 `.SRCINFO` 的包，并把就绪列表交给推送矩阵
- [x] 2.4 `update-packages.yml` 与 `push-to-aur.yml`：新增状态汇总作业，有包失败或任一作业失败即运行失败
- [x] 2.5 `push-to-aur.yml`：提交与推送只处理成功生成 `.SRCINFO` 的包

## 3. 测试

- [x] 3.1 `aur-auto-update`：一个包失败不阻断其余包改写 PKGBUILD，汇总准确记录成败
- [x] 3.2 `aur-auto-update`：`--summary-file` 在部分失败与全部成功下写出一致结构且不改变退出码；更新中途抛错不生成文件
- [x] 3.3 工作流脚本本地实跑：`.SRCINFO` 暂存（部分成功、全部失败、内容未变、PKGBUILD 缺失）、失败包目录映射、状态汇总各场景，`shellcheck` 通过

## 4. 文档与验证

- [x] 4.1 同步 `projects/aur-auto-update/README.md`、`docs/adding-a-package.md`、`docs/troubleshooting.md`
- [x] 4.2 `uv run ruff check projects/` 与 `uv run ty check projects/` 通过；pytest：aur-auto-update 200 项通过
- [ ] 4.3 推送后在真实运行中确认：出现失败包的定时更新仍提交并推送其余包，且运行显示为失败

验证记录：工作流脚本从 YAML 提取后在本机实跑，探测步骤对仓库真实 `config.yaml` 验证了失败包目录映射；本机未安装 actionlint，工作流表达式只经静态核对，未经真实运行。
