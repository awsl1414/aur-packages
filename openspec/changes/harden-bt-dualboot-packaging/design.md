# Design

## Context

锁定的 PyPI 2.1.2 sdist 已通过现有 `b2sums` 校验，包含 `pyproject.toml`、领域测试、CLI 快照和样本，但无独立 `LICENSE`、`COPYING` 或 `NOTICE`。上游元数据声明 MIT；内嵌文本的版权行出处未核实，不推定或改写。wheel 声明的入口为 `bt-dualboot`。

## Goals / Non-Goals

**Goals:** 保留现有入口与提权行为，补充正确的可选依赖及说明，并在打包时检查刚构建的 wheel。

**Non-Goals:** 不更换源码或重新编写许可证，不跑完整上游套件，不改变更新配置，不新增安装钩子，不安装到宿主机或发布。

## Decisions

1. 在 `optdepends` 中注明 `sudo` 仅用于非 root 自动提权。保留 wheel 入口，用包目录 README 说明命令与可选依赖并删除未注册的 `.install`；不引入 pacman 钩子。
2. 保留现有 Hatchling、`python-build`、`python-installer` 流程。`check()` 在构建临时目录创建不引导 pip、可访问 Arch 系统测试依赖的 venv（`--without-pip --system-site-packages`，这里的系统包指构建环境内的 Arch 包）。用该环境的解释器调用已有 `installer` 安装刚生成的 wheel，仅在该环境运行 `pytest tests/domain/test_models.py`；关闭 pytest 插件自动加载，避免从当前目录或 `PYTHONPATH` 误导入源码。仅设置 `PYTHONPATH=src` 不足，因为包导入需要 wheel 的发行版元数据。Arch recipe 继续用 Arch 提供的解释器和构建工具，不在打包流程中使用 uv 下载或解析依赖。
3. `python-pytest` 由 Arch extra 提供，只加入 `checkdepends`，审查宿主未安装，无需为验证装到宿主机。所选测试只在内存构造领域模型；`conftest.py` 无自动夹具。CLI 快照需要 `syrupy`，所选测试不需要；已审阅的测试未发现 `time-machine` 被使用，两者均不添加。
4. 不改源 URL、校验和及现有 MIT 声明和路径。保持 `pkgver=2.1.2`，递增 `pkgrel` 并由 `makepkg --printsrcinfo` 生成 `.SRCINFO`。

## Risks / Trade-offs

- venv 隔离安装位置，不是安全沙箱；验证须在无网络、非 root、未暴露宿主蓝牙/Windows 数据的构建环境内做，依赖和已校验的 sdist 须预先备齐。无符合约束的环境时如实报告未跑检查及未验证产物，不把静态检查当测试通过。
- 仅验证过 2.1.2 的测试文件布局和行为，不承诺后续 sdist 保留相同路径或测试隔离性。升级时重新审查，不能自动扩大到 CLI、真实配对数据或注册表测试。
