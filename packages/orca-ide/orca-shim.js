'use strict';
// 上游把 Electron 运行时与 resources/ 一起发布，代码里直接用 process.resourcesPath
// 定位 orcad-template、ripgrep 与 resources/plugins；系统 Electron 下它指向
// /usr/lib/electron45/resources，这里在应用加载前改回本包的安装目录。
//
// argv 里的两样东西必须摘掉，否则会被应用的 CLI 解析器当成子命令：
//   --require <本文件>   Electron 认这个开关，但不清除，原样传给应用
//   <APPDIR>/app.asar    Electron 靠它定位应用，应用自己也会解析 argv
//
// 打包态由本包启动器设置，不依赖 Electron 提供者的包装脚本。

const path = require('node:path');

const APPDIR = __dirname;
const APP_ENTRY = path.join(APPDIR, 'app.asar');

if (process.resourcesPath !== APPDIR) {
    Object.defineProperty(process, 'resourcesPath', {
        value: APPDIR,
        writable: false,
        configurable: true,
        enumerable: true,
    });
}

const argv = process.argv;
const launcherArgs = argv.findIndex((arg, index) => arg === '--require'
    && argv[index + 1] === __filename && argv[index + 2] === APP_ENTRY);
if (launcherArgs !== -1) {
    argv.splice(launcherArgs, 3);
}
