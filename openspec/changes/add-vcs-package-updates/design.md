# 设计

## 决策：用 `git ls-remote` 而非克隆

VCS 版本查询只需远端 HEAD 的提交 SHA。`git ls-remote <url> HEAD` 返回一行、
不落盘、无需认证（公开仓库）、耗时远低于克隆（`vtype-linux` 全量克隆约 1 MB
+ 120 个对象）。定时任务每 4 小时跑一次，没有必要为比对而克隆。

代价：拿不到本地 `git rev-list --count` 那样的提交计数。若 `pkgver` 采用
`r<count>.<sha>`（本仓库 `vtype-linux-git` 的现有格式），自动化无法独立算出
`count`，只能沿用 PKGBUILD 里已有的计数。

由此确定版本策略：

- **比对**只用短 SHA 前缀
- **新版本号**沿用 PKGBUILD 里 `pkgver` 的现有前缀（`r<count>.`），只替换短 SHA
- 若 `pkgver` 不含可识别的短 SHA，则回退为 `r<epoch-second>.<sha>`：仍满足
  `r<数字>` 前缀结构，下次可被正常识别；不含连字符，且 epoch 秒单调递增

回退分支不能用日期 `YYYYMMDD` 作前缀。同一天内远端出现两次新提交时前缀相同，
比较会落到短 SHA 段；`compare_versions` 对非数字段按字符串比较，`1234567` 排
在 `abcdef1` 之前，新版本会被判为更旧、AUR 侧出现降级。epoch 秒与短 SHA 的
字典序无关，不会踩到这个问题。

不做全量克隆换取精确计数：那会让每次定时检查都为每个 git 包拉一次完整历史，
与「VCS 包会越来越多」的目标冲突。

## 决策：`vcs` 与 `github` 互斥

两者都提供「版本 + URL」，同时存在时谁覆盖谁取决于执行顺序，属难以推理的状态。
配置加载期直接拒绝，错误信息点名冲突字段。`vcs` 包本就不该有发布产物，
`github` 段对它没有意义。

## 配置形态

```yaml
packages:
  vtype-linux-git:
    name: vtype-linux-git
    pkgbuild: "packages/vtype-linux-git/PKGBUILD"
    enable: true
    arch:
      - x86_64
      - aarch64
    vcs:
      repo: "https://github.com/zhl-HFUT/vtype-linux.git"
      ref: "HEAD"          # 可选，默认 HEAD；可指向分支或 tag
      short_sha_length: 7  # 可选，默认 7；须与 PKGBUILD 中短 SHA 长度一致
```

`repo` 是完整克隆 URL（带 `.git` 后缀），与 PKGBUILD 的 `source` 一致，便于人工
对照。不自动从 PKGBUILD 解析 URL：解析 PKGBUILD 需要 shell 求值，成本与风险都
高于写死一处。

`arch` 对 VCS 包仅用于文档一致性；不参与下载，也不影响更新逻辑。保持必填是
为了与既有包配置结构统一。

## 更新路径

`package_updater.update_package` 在读取配置后先判 `vcs`：

```
if package_config.vcs is not None:
    return await self._update_vcs_package(...)
```

`_update_vcs_package` 的步骤：

1. `PackageVersionProvider` 走 `VcsVersionProvider`（新增），调用
   `git ls-remote <repo> <ref>`，解析首列 SHA
2. 截取 `short_sha_length` 位，与 `PKGBUILDEditor.get_pkgver()` 中的短 SHA 比对
   （用 `re.search(r'([0-9a-f]{N})$')` 从版本末段取，兼容 `r120.c1cb167` 与
   `20261202.c1cb167` 两种形态）
3. 相同 → 返回成功、不改文件、日志记「已是最新」
4. 不同 → 构造新 `pkgver`（保留旧版本中短 SHA 之前的部分），`update_pkgver`、
   `update_pkgrel(1)`、`save`
5. 全程不触碰 `source` / `sums`

`git` 缺失、远端不可达、输出格式不符 → 抛错使该包记为失败，不影响其他包
（`update_package` 既有 try/except 已覆盖）。

## 不进入 metadata

`aur-metadata` 的职责是采集「版本 + 下载 URL」。VCS 包没有发布产物、`source`
不可由 URL 替换，注册进去只会得到一条永远无法推进的记录。`packages.toml`
不新增条目。

## CI 无需改动

`update-packages.yml` 判定推送的依据是「PKGBUILD 有 diff」或「AUR 上不存在」。
VCS 包被 updater 改写 `pkgver` 后天然落入前者，`.SRCINFO` 由既有 matrix 重新生成。

## 风险

- `git ls-remote` 依赖构建机可访问 GitHub。CI 环境可访问；本地失败只影响该包。
- 短 SHA 前缀碰撞概率极低（7 位十六进制，同仓库内需 1/16^7）。
- 若维护者手改 `pkgver` 而没同步改上游提交，下次检查会把 SHA 改回上游真实值；
  这是 VCS 包的预期语义。
