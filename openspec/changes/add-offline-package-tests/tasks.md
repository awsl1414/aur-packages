# 任务

## 1. 夹具

- [x] 1.1 抓取真实上游响应存入 `projects/aur-metadata/tests/fixtures/`：QQ pcConfig、
  PyPI bt-dualboot-ng、SoloMD release、Trae 国际/国内 manifest、ZCode deb 头部
- [x] 1.2 确认既有夹具（orca / rustmusic / zen / navicat / qingjian）均为真实响应

## 2. aur-metadata 采集链路

- [x] 2.1 新增 `tests/test_collect_pipeline.py`：从真实 `packages.toml` 取定义、
  `get_parser` 构造解析器、`FakeFetcher` 喂夹具、`PackageService.collect_version`
  落库，参数化覆盖全部已登记包
- [x] 2.2 增加一致性测试：包清单与用例清单不一致时失败
- [x] 2.3 增加失败路径：抓取失败落 failed 行、重复采集不膨胀历史、QQ 签名失败
  不产出假 success
- [x] 2.4 `tests/fakes.py` 的 `FakeFetcher` 支持按 URL 匹配的 `dict` 文本

## 3. aur-auto-update 更新链路

- [x] 3.1 新增 `tests/test_package_updater_flow.py`：单架构版本升级、双架构独立
  更新、版本不变哈希不变、版本不变哈希变化、metadata 失败、下载失败、PKGBUILD 缺失
- [x] 3.2 校验和期望值由真实 `calculate_file_hash` 计算，并有测试验证其与生产路径同源

## 4. 文档与指令

- [x] 4.1 `docs/adding-a-package.md` 增加「补离线测试（必做）」小节
- [x] 4.2 `projects/aur-metadata/README.md` 增加离线采集测试说明
- [x] 4.3 `projects/aur-auto-update/README.md` 增加更新链路测试说明
- [x] 4.4 `.rulesync/rules/aur-metadata.md` 增加「包更新测试必须离线 mock」小节并
  重新生成（`rulesync generate --check` 通过）

## 5. 验证

- [x] 5.1 `cd projects/aur-metadata && uv run pytest`：264 passed
- [x] 5.2 `cd projects/aur-auto-update && uv run pytest`：214 passed
- [x] 5.3 `uv run ruff check projects/`、`uv run ty check projects/`：通过
- [x] 5.4 `openspec validate --all --strict`：通过
