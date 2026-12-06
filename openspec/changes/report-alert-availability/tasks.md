# Tasks

## 1. 共享库

- [x] 1.1 按配置构造投递器时保留不可用原因与「配置错误」标记；构造异常降级为不可用并记录堆栈
- [x] 1.2 投递结果写日志：成功（含成功渠道）、全部失败、冷却抑制、无渠道跳过
- [x] 1.3 移除仅有测试使用的渠道列表构造包装，测试直接构造投递器

## 2. 应用接入

- [x] 2.1 `aur-metadata`：启动时输出告警可用性结论，删除 lifespan 里的构造兜底
- [x] 2.2 `aur-metadata`：定时采集失败日志按是否接入渠道分别写「已触发告警」或「未配置可用告警渠道，跳过告警」
- [x] 2.3 `aur-auto-update`：跳过失败告警时输出原因，渠道全部不可用按 WARNING 记录

## 3. 测试

- [x] 3.1 `aur-notify`：不可用原因的各分支、环境变量开关优先、构造异常降级、投递结果日志
- [x] 3.2 `aur-metadata`：未配置与已配置渠道下定时失败日志的措辞、启动结论的三种措辞
- [x] 3.3 `aur-auto-update`：跳过告警的原因与日志级别

## 4. 文档与验证

- [x] 4.1 同步 `projects/aur-notify/README.md`、`projects/aur-metadata/README.md`、`docs/troubleshooting.md`
- [x] 4.2 `uv run ruff check projects/` 与 `uv run ty check projects/` 通过；pytest：aur-notify 29 项、aur-metadata 279 项、aur-auto-update 196 项通过
- [ ] 4.3 部署后确认 `sheng` 上的 `aur-metadata` 启动日志出现「失败告警已启用，可用渠道: bark」
