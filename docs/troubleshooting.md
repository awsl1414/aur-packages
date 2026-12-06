# AUR 包已知问题

按包列出各包在 Arch Linux 上的已知问题及处理方式。

---

## Trae 系列（trae / trae-sg / trae-us / trae-cn）

### 捆绑 GCC 运行时库导致 ckg 索引崩溃

**路径**：`resources/app/modules/ckg/binary/`

上游为 Ubuntu 打包，捆绑了 GCC 运行时库 `libstdc++.so.6` 和 `libgcc_s.so.1`。这些库通过 `start.sh` 的 `LD_LIBRARY_PATH` 优先加载，与 Arch 的 `gcc-libs` 产生 ABI 冲突，导致 ckg 进程启动即崩溃（exit code 256），项目索引功能完全失效。

**处理**：`package()` 中删除这两个文件，ckg 回退使用系统 `gcc-libs`（`libstdc++` 向后兼容）。其他捆绑库（`libzmq`、`libsodium`、`libpgm`）保留，可能是上游定制构建。

### makepkg 缓存冲突

上游下载 URL 文件名不含版本号（如 `Trae-linux-x64.tar.gz`、`Trae_CN-linux-x64.tar.gz`），makepkg 在 `SRCDEST` 中缓存旧文件，版本更新后校验和不匹配。

**处理**：`source` 声明中使用 `::` 别名添加 `${pkgver}-${pkgrel}`。

### tarball 内包含冗余文件

解压后包含 GPG 签名文件（`.asc`）、Windows 批处理文件（`.bat`）、构建系统日志（`rush-logs/`），增加包体积。

**处理**：`package()` 末尾统一清理。

---

## Navicat（navicat17-premium-zh-cn）

### 捆绑 libsystemd 与系统 libmount 不兼容

Navicat AppImage 捆绑了自己的 `libsystemd.so`，但运行时链接系统的 `libmount.so`（来自 `util-linux`）。两个库之间存在版本耦合，混合使用导致运行时错误。

**处理**：启动脚本 `navicat.sh` 通过 `LD_PRELOAD` 强制优先加载系统的 `libsystemd.so.0`：

```bash
export LD_PRELOAD="/usr/lib/libsystemd.so.0${LD_PRELOAD:+:$LD_PRELOAD}"
```

---

## 青简（qingjian-fcitx5-bin）

### 设置程序界面全是豆腐块，或直接退出

`qingjian-settings` 用自己带的渲染引擎（bamboo-slip + cosmic-text）画界面，**不读 fontconfig**，
只在编译期写死的路径清单里找字体（`crates/bamboo-slip/src/fonts/linux.rs`）。清单里能命中 Arch 的只有：

| 用途 | 清单中的路径 | 提供者 |
| --- | --- | --- |
| 界面字体 | `/usr/share/fonts/noto/NotoSans-Regular.ttf` | `noto-fonts` |
| 中文 | `/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc` | `noto-fonts-cjk` |
| emoji | `/usr/share/fonts/noto/NotoColorEmoji.ttf` | `noto-fonts-emoji` |

因此 MiSans、思源黑体、文泉驿这些都没用——装在别的目录里，引擎看不到。缺中文时界面全是
豆腐块，下拉里的「简体中文 / 繁體中文 / 日本語 / 한국어」也一起消失（它们也是中文渲染）；
缺界面字体会直接 `Error: Render(NoUiFont {...})` 退出，连窗口都没有。

**处理**：`depends` 里声明 `noto-fonts` 与 `noto-fonts-cjk`，`optdepends` 里给 `noto-fonts-emoji`。
排查用 `RUST_LOG=bamboo_slip=debug qingjian-settings`，看 `字体库就绪 faces=N`：正常是 4，
只有 3 就说明 CJK 字体没加载上。`qingjian-settings --png <目录>` 可把各页渲染成 PNG 离线核对。

---

## Antigravity headless 服务版（antigravity-server-bin-beta）

### Web 控制台 404，只有 API 能通

上游 `antigravity-server` 按 **exe 相对路径** `../share/antigravity/dist` 找前端资源，找不到时
只打一条 warning 就退化成纯 API 代理：`/health` 与 `/v1` 正常，`/` 返回 404。

**处理**：本包启动器已设置 `ABV_DIST_PATH=/opt/antigravity-server-bin-beta/dist`。若看到
`未找到前端静态资源目录 (dist)`，先确认 `dist/` 随包安装；自行改过安装布局时要同步改
`launcher.sh` 里这个变量。

### 误以为 headless 不需要 GTK / WebKit

`antigravity-server` 与桌面版由同一条 Tauri + WebKitGTK 构建链产出，`readelf -d` 的 NEEDED
含 `libwebkit2gtk-4.1.so.0`、`libgtk-3.so.0`、`libsoup-3.0.so.0` 等。「headless」只表示
不开窗口，动态加载器在进程启动时就要解析这些库。删掉 `depends` 会直接启动失败
(`error while loading shared libraries`)，不要把 `namcap` 的 "may not be needed" 告警当成
可以移除的依据。

### 服务默认监听 0.0.0.0

`antigravity-server` 不传 `--host` 时绑 `0.0.0.0:8045`，本包的 user unit 也不覆盖它，
所以直接执行与 `systemctl --user` 启动的默认值一致。这个进程持有 OAuth 令牌、账号数据与
API Key，对外开放前先确认网络边界。

| 启动方式 | 默认监听 |
| --- | --- |
| 直接执行 `antigravity-server-bin-beta` | `0.0.0.0:8045` |
| 包的 user unit | `0.0.0.0:8045`（不覆盖上游默认） |
| `docker run -p 8045:8045` | `0.0.0.0`，靠宿主防火墙与端口映射控制 |

### `--host` 单独使用无效

上游 clap 参数解析的缺陷：`-h/--host` 的取值只在**同一条命令行里同时出现 `-p/--port`** 时
才被采纳。`--host=127.0.0.1`、只写 `--host 127.0.0.1`、只写 `-p 9000`，实测全部落回
`0.0.0.0:8045`。这也会让参数文件里的单行 `--host` 静默失效。

```bash
antigravity-server-bin-beta -p 8045 -h 127.0.0.1   # ✓ 成对给才生效
antigravity-server-bin-beta -h 127.0.0.1           # ✗ 被忽略，仍监听 0.0.0.0
```

需要可靠收窄监听时优先用 `ABV_BIND_LOCAL_ONLY=1`（布尔语义，不依赖参数配对）；
两者同时存在时命令行 `--host` 覆盖环境变量。

验证方法：启动后看日志的 `📍 Listen:` 行，或 `ss -ltn | grep 8045`。

### 让 user unit 只监听本机

unit 不设置监听地址。需要收窄时用 drop-in：

```bash
systemctl --user edit antigravity-server-bin-beta.service
```

```ini
[Service]
Environment=ABV_BIND_LOCAL_ONLY=1
```

改完 `systemctl --user daemon-reload && systemctl --user restart antigravity-server-bin-beta.service`，
`ss -ltn | grep 8045` 应显示 `127.0.0.1:8045`。想改绑具体网卡则用
`ExecStart=/usr/bin/antigravity-server-bin-beta -p 8045 -h 100.x.y.z`（`-h` 与 `-p` 必须成对）。

### 未登录时服务不运行

user unit 依赖用户会话的 systemd 实例。`loginctl show-user <你> -p Linger` 为 `no` 时，
登出后实例随之停止。需要开机即运行：`loginctl enable-linger`。

### 找不到 Web 控制台登录密码

密码就是 API Key，存放在 `~/.antigravity_tools/gui_config.json` 的 `proxy.api_key`：

```bash
jq -r '.proxy.api_key' ~/.antigravity_tools/gui_config.json
```

三个容易误判的点：

- 字段在 `proxy` 子表下，不在顶层；`admin_password` 为 `null` 表示「与 API Key 相同」
- 日志只打印 `🔑 Current API Key: set`，从不输出明文，所以 journalctl 里查不到值
- `GET /` 恒为 200，控制台页面本身不挡未登录访问；认证作用在 `/v1` 接口

### 与桌面版包冲突

`antigravity-tools-bin`（GUI 版）解包后同样提供 `/usr/bin/antigravity-server`，与本包抢同一
路径，两者互相 `conflicts`。装本包前先移除桌面版，或反过来——不要指望共存。

---

## 通用

### 修改本地源文件后 hash 不匹配

本地源文件（`.sh`、`.desktop`、`.service`、`.install`）列入 `source=()` 数组，makepkg 会校验其哈希。修改文件内容但未更新 PKGBUILD 中对应的校验和（如 `b2sums`、`sha512sums`）会导致构建失败。

**处理**：修改本地源文件后必须同步更新 PKGBUILD 中对应的校验和。

### deb 数据层压缩格式不固定

makepkg 解包 deb 后，数据层文件名由上游决定：多数包是 `data.tar.xz`，也有用 `data.tar.gz` 的（如 rustmusic）。在 `package()` 里写死 `data.tar.xz` 会在后一类包上构建失败。

**处理**：先 `bsdtar -tf <deb>` 确认实际文件名，再在 `package()` 中对应解包。仅支持单一格式的包，可参考 `structure/<pkgname>.txt` 快照确认。

### 预编译包删掉 unpacked 目录后留下空目录

按 `app.asar.unpacked/...` 路径裁剪平台专属文件（如 `bin/adb-win`、`@swc/core-win32-*`）时，
如果该目录是父目录里唯一的项，删除后父目录变空，`namcap` 会报
`Directory (...) is empty`。空目录本身无害，但会在构建日志里被当成问题反复出现。

**处理**：裁剪后对父目录补 `rmdir ... 2>/dev/null || true`。不要用 `rm -rf` 父目录——
上游后续版本可能往同一目录加 Linux 文件，静默删掉父目录会把它们一起带走。

### source 校验和字段按算法分开，不能混用

`b2sums` 只接受 b2sum 值、`sha512sums` 只接受 SHA-512 值，把 sha512 输出塞进 `b2sums`
会在构建期报「一个或多个文件没有通过有效性检查」，且不指出算法不匹配。

**处理**：两种算法的摘要都是 128 个十六进制字符，不能凭长度区分。按 PKGBUILD 的字段名选用对应工具。

### 上游启动脚本用 BASH_SOURCE 推导根目录

上游脚本常以 `dirname "$(readlink -f "$0")"/..` 求安装根目录，这假设脚本位置是 `<root>/bin/`。
Arch 把启动器装到 `/usr/bin/` 时该推导得到 `/usr`，运行时找不到 `resources/`。

**处理**：启动器里把 `APPDIR` 写成字面量（`/opt/<pkg>` 或 `/usr/lib/<pkg>`），并在 PKGBUILD 里
用 `# NOTE:` 标注路径耦合。若沿用上游相对路径启动器，须把脚本实际安装在 `<root>/bin/`，
再从 `/usr/bin/` 建链接；把脚本直接复制到 `/usr/bin/` 不满足这个前提。

### 验证 GUI 时不要只按窗口标题查

`xdotool search --name X` 匹配的是窗口标题。Electron 应用标题通常是本地化文本
（微信开发者工具是「项目列表」），按英文名查会得到 0 命中，误判成窗口没起来。

**处理**：用 `xprop -root _NET_CLIENT_LIST` 枚举全部顶层窗口，再逐个 `xprop -id <win> WM_CLASS _NET_WM_NAME`。
Wayland 原生窗口不在 X 列表里，验证时用 `--ozone-platform=x11` 强制走 XWayland。

### 配置了告警却收不到

先看日志里的可用性结论，原因会直接指向下表某一项：

- `aur-metadata` 启动时输出 `失败告警已启用，可用渠道: …`，或带原因的
  `失败告警不可用：…` / `失败告警未生效：…`
- `aur-auto-update` 有包失败时输出 `跳过失败告警：<原因>`

| 日志里的原因 | 处理 |
| ------------ | ---- |
| `环境变量 AUR_NOTIFY_ENABLED 关闭了告警` | 环境变量优先于配置开关，检查部署环境与 compose 的 `environment` |
| `配置未启用告警（notifications.enabled 不为 true）` | 打开配置里的 `notifications.enabled`；`[notifications]` 段缺省即关闭 |
| `未配置告警渠道` | 在 `notifications.channels` 补渠道，或用 `AUR_NOTIFY_CHANNELS` 整段提供 |
| `已配置的告警渠道均不可用…` | `type` 拼错或必填字段缺失（email 需 host/sender/recipients，bark 需 device_key），紧邻上方有逐条的「已跳过」原因 |
| `构造告警渠道时异常，详见上方日志` | 渠道选项类型非法（如把 `ttl` 写成了表），按上方的异常堆栈修正 |

渠道可用但仍然收不到，再查这三项：

1. **凭证是否读到**：环境变量名是 `AUR_NOTIFY_<TYPE>_<FIELD>`，只覆盖配置里已出现的
   字段——配置里没写 `password` 时，`AUR_NOTIFY_EMAIL_PASSWORD` 不会被采纳。
2. **是否被节流**：metadata 有 `cooldown_seconds`，同包同错误在窗口内只发一次；
   日志里「告警已抑制」即此情况。
3. **投递是否失败**：日志里「告警渠道 … 投递失败」给出渠道返回的错误，
   「告警投递失败，所有渠道均未送达」是汇总行；Bark 返回非 2xx 会走到这里。告警失败
   不影响主流程，因此不会改变退出码。

确认配置能被加载：`aur-auto-update --list`。

定时更新工作流把仓库 Secrets 注入为 `AUR_NOTIFY_*` 环境变量：`AUR_NOTIFY_ENABLED`、
`AUR_NOTIFY_CHANNELS`（JSON 渠道列表）与 `AUR_NOTIFY_BARK_DEVICE_KEY` 等凭证变量。
Secrets 未设置时沿用仓库内默认关闭的 `config.yaml`，失败日志会出现
`跳过失败告警：配置未启用告警`。变量含义与占位写法见 `projects/aur-notify/README.md`。

### 定时更新因单个包失败而显示失败

单个包失败（上游 release 404、下载超时、取不到版本）不会阻断其余包：`Detect updates` 作业
保持成功并给失败包打 `::warning::`，其余有改动的包照常生成 `.SRCINFO`、提交并推送 AUR。
最后的 `Report workflow status` 作业把失败包逐条列为 `::error::`，整个运行因此显示为失败。

- **看是哪些包、为什么**：`Report workflow status` 的注解，或 `Detect updates` 日志末尾的
  「以下包更新失败」；配置了告警渠道时还会收到一条汇总告警
- **失败包本轮不会推送**：包括 AUR 上尚不存在的新包。它的 PKGBUILD 保持原样，下一轮自动
  重试，上游恢复后会自行跟上
- **`Detect updates` 作业本身失败才是整体异常**：依赖同步、配置解析、`aria2c` 缺失或进程
  崩溃导致没有产出汇总文件，此时不会有任何包被推送，按该作业的日志处理
- 手动 `Push to AUR` 工作流同理：`.SRCINFO` 生成失败的包被跳过，其余包照常推送，运行显示为失败

### 上游包在境外下载慢，CI 每次卡在计算校验和

校验和默认由 `aur-auto-update` 在 GitHub Actions 里下载安装包计算。上游在国内时这一步会
被境外网络拖慢或失败。这类包改由国内部署的 `aur-metadata` 计算：

1. 在 `projects/aur-metadata/configs/packages.toml` 的 `[[packages]]` 条目加 `compute_hashes = true`
2. 删掉部署机的 `data/aur_packages.db`，否则新增列不生效、服务起不来
3. 部署新版镜像（`configs/` 打进镜像，改仓库配置后必须重建或拉取新镜像，挂载 `data/` 与
   `config.docker.toml` 就够了）：`docker compose pull && docker compose up -d`
4. 等一轮采集完成，`curl https://<metadata>/api/v1/packages/<name>` 确认返回了 `hashes`

开启后每轮采集都会下载一次安装包（版本未变也下载，以捕捉滚动发布的同名文件覆盖）。

**判读日志**：命中服务端值的轮次会输出 `采用服务端校验和: [...]`，且不再有该包的
`下载安装包并本地计算校验和`；版本前进、版本未变、版本降级三条路径都一样。取数规则见
`projects/aur-metadata/docs/api.md` 的 `hashes` 字段。

`hashes` 缺失本身不判失败：updater 会回退下载本地计算；回退下载失败时，该包按原有的
下载失败语义记为更新失败。已声明 `compute_hashes = true` 的包（响应 `hashes_expected`
为 `true`）出现回退说明服务端这一轮没算出校验和，属异常：日志会记 WARNING 并列出缺失的
架构，回到第 1–4 步确认采集与部署是否生效；`hashes_expected` 为 `false` 或字段缺失时
的回退是按设计本地计算，不告警。

### 手动只检查某些包

`Update Packages` 手动运行可在 `packages` 输入里指定包名，逗号或空格分隔。`config.yaml` 配置键与
`packages/` 目录名两种写法都认（如 `navicat` 与 `navicat17-premium-zh-cn` 指向同一个包）。

- **输入在更新前校验**：未知包名、`enable: false` 或 PKGBUILD 缺失时运行直接失败，注解列出
  问题与全部可用包名，不会带着错字进入更新
- **只回写仓库，不推送 AUR**：提交范围只有选中的包，发布走 `Push to AUR`
- **未选中的包不会被顺带提交**：即使它们有前一轮遗留的改动
- **与定时运行排队**：两者共用 `update-packages` 并发组；手动运行不取消进行中的定时运行，
  因此可能等待，也可能在定时运行刚提交后因非快进而推送失败——重新触发即可
