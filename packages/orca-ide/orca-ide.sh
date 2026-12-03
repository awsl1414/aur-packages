#!/bin/bash
# 一个 /usr/bin/orca-ide 同时服务桌面入口与终端：ELECTRON_RUN_AS_NODE=1 时跑 CLI
# 入口（不需要显示），否则起 GUI。上游把两者拆成 resources/bin/orca-ide 与
# Electron 二进制两处，Arch 只装一个命令。
#
# Electron 用发行版提供的（见 PKGBUILD depends）；orca-shim.js 补上上游构建
# 默认成立、系统 Electron 下不成立的属性。

set -euo pipefail

APPDIR="/usr/lib/orca-ide"
ELECTRON="/usr/bin/electron45"
CLI="${APPDIR}/app.asar.unpacked/out/cli/index.js"
SHIM="${APPDIR}/orca-shim.js"

if [[ ! -x "${ELECTRON}" ]]; then
    echo "${0##*/}: ${ELECTRON} 不存在，请安装 electron45" >&2
    exit 1
fi

# 泄漏的 NODE_OPTIONS 会让 Electron 自带的 Node 因未知 flag 崩溃；上游 shim 同样先收起来
export ORCA_NODE_OPTIONS="${NODE_OPTIONS-}"
export ORCA_NODE_REPL_EXTERNAL_MODULE="${NODE_REPL_EXTERNAL_MODULE-}"
unset NODE_OPTIONS NODE_REPL_EXTERNAL_MODULE

XDG_CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
_ORCA_FLAGS=()
if [[ -f "${XDG_CONFIG_HOME}/orca-ide-flags.conf" ]]; then
    mapfile -t _ORCA_FLAGS < <(grep -v '^[[:space:]]*#' "${XDG_CONFIG_HOME}/orca-ide-flags.conf" |
        grep -v '^[[:space:]]*$')
fi

# CLI 的 open/serve 必须重新进入本启动器；共享 Electron 二进制不包含 Orca 入口。
export ORCA_APP_EXECUTABLE="${ORCA_APP_EXECUTABLE:-/usr/bin/orca-ide}"
export CHROME_DESKTOP="orca-ide.desktop"
export ELECTRON_FORCE_IS_PACKAGED=true

if [[ "${ELECTRON_RUN_AS_NODE:-}" == "1" ]]; then
    exec "${ELECTRON}" "${CLI}" "$@"
fi

exec "${ELECTRON}" "${_ORCA_FLAGS[@]}" --require "${SHIM}" "${APPDIR}/app.asar" "$@"
