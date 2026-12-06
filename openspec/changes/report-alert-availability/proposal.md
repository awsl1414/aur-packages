# Proposal

## Why

告警是旁路能力，但日志无法反映它是否真的生效：没有配置任何渠道时，`aur-metadata` 的定时采集失败仍记录「已告警」，`aur-auto-update` 则静默跳过告警。运维据此误判为「告警已发出、只是没收到」，排查方向被带偏，实际是服务端从未配置渠道。

## What Changes

- 告警未生效时给出可区分的原因：环境变量关闭开关、配置未启用、未配置渠道、已配置渠道全部不可用、构造过程异常
- `aur-metadata` 启动时输出一行告警可用性结论；定时采集失败日志按是否接入渠道分别写「已触发告警」或「未配置可用告警渠道，跳过告警」
- `aur-auto-update` 跳过失败告警时输出原因；配置了渠道但全部不可用按 WARNING 记录
- 每次投递留下结果日志：成功（含成功渠道）、全部渠道失败、冷却窗口内抑制、无渠道跳过
- 告警构造过程出错统一降级为不可用并记录异常，不再由各应用分别兜底
- 共享库只保留按配置构造投递器的入口，渠道实例列表的构造包装移除

## Capabilities

### New Capabilities

- `alert-availability`: 告警不可用时的原因表达、启动与失败日志的措辞契约、构造失败的降级规则与投递结果日志

### Modified Capabilities

无。

## Impact

- `projects/aur-notify`、`projects/aur-metadata`、`projects/aur-auto-update` 的日志输出与内部构造入口
- 无对外契约变更：HTTP API、配置项名称与默认值、环境变量优先级、CLI 参数与退出码均不变，只新增日志
- 不涉及 `packages/*/PKGBUILD`，不改变 `config.yaml` 的配置项与默认值
