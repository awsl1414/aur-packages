---
root: false
targets: ["claudecode", "agentsmd", "antigravity-cli"]
description: "禁止使用弃用功能；发现弃用代码即替换为官方现行推荐写法"
globs: ["projects/**/*.py"]
---

# 禁止使用弃用功能

本项目**不得**新增使用任何已弃用 / 已移除 / 已 EOL 的 API、库、CLI 参数或配置项。

## 发现弃用代码时

不要保留「能跑就行」的旧写法，也不要只加注释——**直接改成官方当前推荐的写法**：

- Python 标准库：`datetime.utcnow()` → `datetime.now(UTC)`；`asyncio.get_event_loop()` → `asyncio.run()` / `asyncio.get_running_loop()`；`typing.List/Dict/Optional/Union` → 内置泛型与 `|`（`typing.Any/Callable/Protocol/Annotated` 仍然可用）；`pkg_resources` / `imp` / `distutils` → `importlib.metadata` / `importlib.resources` / `sysconfig`
- Pydantic v2：`class Config:` → `model_config = ConfigDict(...)`；`.dict()` / `.json()` → `.model_dump()` / `.model_dump_json()`
- FastAPI：`@app.on_event` → `lifespan` 上下文管理器（本项目已用 lifespan）
- httpx / 其它库：以当前版本的官方文档为准；可通过 context7 查询最新推荐用法

## 判断标准

1. 官方文档已标注 deprecated / removed，或发布说明要求迁移 → 一律迁移
2. 依赖包本身 EOL（官方停止维护）→ 不新增，遇到时提出替换方案
3. 不确定是否为弃用时，先查官方文档（context7 / 项目文档），不要凭记忆断言

## 与版本约束的配合

`pyproject.toml` 的依赖下界与 `requires-python` 已固定基线（Python >= 3.13）；
弃用替换需保持在该基线内可用，不得为用新写法而抬高下界，除非在变更提案中说明。
