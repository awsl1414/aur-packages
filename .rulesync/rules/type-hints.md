---
root: false
targets: ["claudecode", "antigravity-cli"]
description: "Python 类型注解规范（projects/ 下代码）"
globs: ["projects/**/*.py"]
---

# 类型注解规范

项目严格使用类型注解：所有函数与方法的参数和返回值都必须有注解。

## 基本规则

- 返回类型必须写：`def get_version(url: str) -> str | None:`，缺返回值注解即为不合格
- `__init__` 返回 `None`；类属性在类体内注解（如 `parsers: dict[str, BaseParser]`）
- 异步函数同样完整注解：`async def download_all(urls: dict[str, str]) -> dict[str, bool]:`

## 使用 3.13+ 语法

```python
# ✓ 联合类型用 |，容器用内置泛型
def parse_version(data: str | None) -> str | None: ...
def get_urls(arch: str) -> list[str]: ...
def get_config() -> dict[str, str]: ...

# ✗ 不要用 Optional/Union/List/Dict（typing 只保留 Callable、Any、Protocol 等）
from typing import Optional, Union, List
```

复杂签名保留 `typing` 的 `Callable`、`Any`、`Protocol`：

```python
from typing import Callable, Protocol

def process_data(
    data: dict[str, Any],
    callback: Callable[[str], bool] | None = None,
) -> bool: ...
```

## 类型检查

```bash
uv run ty check projects/      # 仓库根执行，配置在根 pyproject
uv run ty check -v             # 详细输出
```

第三方库缺注解时用类型存根（`uv add --package <member> --dev types-xxx`）。
