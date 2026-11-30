# Tasks

## 1. 配方与说明

- [x] 1.1 按打包指南添加 `sudo` 的非 root 自动提权说明到 `optdepends`；保留运行依赖和 `/usr/bin/bt-dualboot` 权限行为，不改更新配置。
- [x] 1.2 添加包目录 README，说明命令与 `sudo` 的可选用途；删除未注册的 `.install`，不注册新钩子。该脚本不是 `source` 项，删除不影响 `b2sums`。

## 2. 构建检查

- [x] 2.1 添加唯一检查依赖 `python-pytest`，用不引导 pip 的临时 venv 安装本次 wheel，关闭插件自动加载并只运行 `tests/domain/test_models.py`；失败时终止构建。不要添加 `syrupy`、`time-machine` 或改用其他下载源。

## 3. 元数据与验收

- [x] 3.1 保持 2.1.2 的锁定 sdist、`b2sums`、MIT 声明与许可证位置；递增 `pkgrel`、重生成 `.SRCINFO`，并检查 `makepkg --printsrcinfo` 输出与文件完全一致。
- [x] 3.2 在依赖及已校验 sdist 预先备齐的独立 Arch 构建环境中，以非 root、无网络、无宿主蓝牙或 Windows 数据挂载执行构建；记录 wheel 安装到临时环境和领域模型测试子集的结果，不运行 CLI 或读取真实数据。
- [x] 3.3 静态检查产物清单中 `/usr/bin/bt-dualboot` 与 `/usr/share/licenses/bt-dualboot-ng/LICENSE`，以及无新增安装钩子。缺安全隔离环境时注明哪些动态检查或产物检查未执行，不改宿主依赖、不自动安装或发布。

## 验证记录

- `bash -n PKGBUILD` 通过；`makepkg --printsrcinfo` 与 `.SRCINFO` 无差异，锁定 sdist 的 BLAKE2b 校验通过。
- 在非 root、独立网络命名空间的 Bubblewrap 构建环境使用 Arch `/usr` 只读绑定，无宿主蓝牙/Windows 数据挂载。临时只读叠加层中的 pytest、iniconfig、pygments 来自 Arch extra，逐一核对仓库 SHA-256；未安装宿主依赖。`makepkg --nodeps` 跳过不能感知叠加层的 pacman 依赖检查，实际构建、安装 wheel 到 venv 与指定领域模型测试均通过（11 项）；离线环境没有 pacman 同步数据库，生成 `.BUILDINFO` 时仅有缺库警告。
- `bsdtar -tf` 确认产物包含 `usr/bin/bt-dualboot` 和 `usr/share/licenses/bt-dualboot-ng/LICENSE`，不含 `.INSTALL`；`.PKGINFO` 显示 `2.1.2-2`、预期的 `sudo` 可选依赖和唯一的 `python-pytest` 检查依赖。
