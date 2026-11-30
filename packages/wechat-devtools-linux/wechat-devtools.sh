#!/bin/bash
set -euo pipefail

APPDIR="/opt/wechat-devtools-linux"

DATA_DIR="${XDG_CONFIG_HOME:-${HOME}/.config}"
APP_NAME="$(jq -er '.name | strings | select(test("^[a-zA-Z0-9][a-zA-Z0-9._-]*$"))' \
    "${APPDIR}/resources/app.asar.unpacked/package.json")"

export WECHAT_DEVTOOLS_DIR="${APPDIR}/electron"
export APPDATA="${DATA_DIR}/${APP_NAME}/app"
export USERPROFILE="${APPDATA}"
export PATH="${APPDIR}/bin:${APPDIR}/electron:${PATH}"

mkdir -p "${APPDATA}"

# .build_time 变化说明上游换了运行时，旧缓存里的编译产物不兼容，必须清掉
if [[ -f "${APPDATA}/.build_time" ]] &&
    ! cmp -s "${APPDATA}/.build_time" "${APPDIR}/resources/.build_time"; then
    rm -rf "${APPDATA}/WeappCache" "${APPDATA}/WeappVendor" "${DATA_DIR}/wechat_devtools"
fi
cp -f "${APPDIR}/resources/.build_time" "${APPDATA}/.build_time"

[[ -f "${APPDATA}/.install_path" ]] || echo "${APPDIR}" >"${APPDATA}/.install_path"

exec env LANG=zh_CN.UTF-8 "${APPDIR}/electron/electron" "${APPDIR}/resources/app" "$@"
