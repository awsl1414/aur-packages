# Graph Report - aur-packages  (2026-11-30)

## Corpus Check
- 163 files · ~68,391 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 54 file(s) not represented in the graph (top: (none) 36, .install 7, .desktop 6)
- WARNING: 54 of 223 files seen (24%) have no supported extractor and are missing from this graph entirely. It may look complete while representing only part of the codebase.

## Summary
- 2235 nodes · 4090 edges · 228 communities (136 shown, 92 thin omitted)
- Extraction: 89% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 445 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `2f4684a6`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- test_package_seeder.py
- PKGBUILDEditor
- test_schedule_service.py
- Path
- .load_from_yaml
- package_seeder.py
- package_service.py
- AUR 打包实践指南
- PackageUpdater
- ApiParser
- json
- test_package_service.py
- aur-packages
- db/__init__.py
- get_parser
- test_package_service_deb.py
- Fetcher
- AppImage 解包
- Electron 直装（tarball）
- 类型注解规范
- CONTRIBUTORS List
- deb 解包
- DLAGENTS 自定义下载代理 [推荐实践]
- aur-auto-update
- linuxqq-nt Package
- 源码编译
- linuxqq-get-url.sh
- structure/
- 版本 [官方规范]
- 依赖 [官方规范]
- linuxqq.sh
- navicat17-premium-zh-cn
- trae-sg
- trae-us
- keep-alive.yml
- test_package_updater_checksums.py
- zen-browser-twilight.sh
- test_base_parser.py
- navicat.sh
- trae-cn.sh
- test_rule_parser.py
- CLAUDE.md Project Instructions
- linuxqq-nt package (Electron QQ)
- AUR 包已知问题
- update-packages.yml
- trae-sg/trae.sh
- trae/trae.sh
- trae-us/trae.sh
- trae
- aur-metadata/AGENTS.md
- CONTRIBUTING Guide
- README - AUR Package Auto-Updater
- linuxqq-nt
- CONTRIBUTORS.md
- BaseParser Plugin Pattern
- zen-browser-twilight-bin
- test_api_packages.py
- rule.py
- generate_download_filename
- navicat17-premium-zh-cn Package
- trae Package (China CDN)
- trae-cn Package (Domestic)
- trae-sg Package (Singapore CDN)
- trae-us Package (US CDN)
- ADDED Requirements
- Requirement: 支持的哈希算法集合
- test_app_integration.py
- test_cli_healthcheck.py
- aur_metadata/cli.py
- with
- PackageConfig
- compare_versions
- Package
- _make_fetcher
- openspec/config.yaml
- steps
- 二、aur-metadata 修复清单
- test_pkgbuild_editor.py
- aur-packages
- with
- PKGBUILD 打包规范（要点）
- 注释规范
- PKGBUILD 打包规范（要点）
- aria2c Multi-threaded Downloader
- makepkg Build Tool
- namcap PKGBUILD Linter
- typing
- uv Package Manager
- .collect_hashes
- CollectThrottledError
- ParsedPackage
- package_service.py
- navicat17-premium-zh-cn package (Chinese Simplified)
- Trae AI IDE by ByteDance (CDN variants)
- zen-browser-twilight-bin package (Firefox-based nightly)
- package_updater.py
- httpx
- aur-metadata/tests/test_config.py
- PackageService
- calculate_file_hash
- 禁止使用弃用功能
- DebParser
- PackageService
- ConfigLoader
- rule.py
- aur_metadata/config.py
- FakeFetcher
- _make_downloader
- z-code.sh
- test_response.py
- AUR 包自动更新工具
- 注释规范
- _validate_hash_algorithm
- Proposal
- 贡献指南
- PackageInfo
- pytest
- z-code
- _Hash
- aur-metadata
- aur-packages
- load_registry_from_db
- .parse_version
- .version_from_package_head
- test_rule_deb_parser_version_from_package_head
- navicat
- orca-ide
- rustmusic
- trae
- trae-cn
- trae-sg
- TestUpdateSourceEdgeCases
- 添加新软件包
- aur-metadata
- trae-us
- z-code
- zen-browser
- test_package_version_provider.py
- packages.py
- test_fetcher_head.py
- .fetch_head
- push-to-aur
- Tasks
- 禁止使用弃用功能
- generate-srcinfo
- get_package
- AppConfig
- aur_auto_update/config.py
- 类型注解规范
- _zcode_parser
- rustmusic
- TestGithubSourceConfig
- response.py
- calculate_file_hash
- load_packages
- make_package
- openspec-explore/SKILL.md
- Doing a step without its skill
- push-to-aur
- PackageConfig
- _FakeAsyncClient
- steps
- .version_from_package_head
- Answers to common questions
- jobs
- 禁止使用弃用功能
- _Handler
- commit
- generate-srcinfo
- aur-auto-update
- aur-metadata 成员约定
- orca-ide
- CollectThrottledError
- aur-metadata 成员约定
- where-things-stand.md
- SyncReport
- Conventional Commits Standard

## God Nodes (most connected - your core abstractions)
1. `PKGBUILDEditor` - 65 edges
2. `PackageService` - 44 edges
3. `RuleParser` - 42 edges
4. `AppConfig` - 39 edges
5. `PackageConfig` - 36 edges
6. `BaseParser` - 33 edges
7. `ApiParser` - 32 edges
8. `PackageUpdater` - 32 edges
9. `make_app_config()` - 29 edges
10. `FakeScheduler` - 27 edges

## Surprising Connections (you probably didn't know these)
- `Goals / Non-Goals` --references--> `HashAlgorithmEnum`  [INFERRED]
  openspec/changes/archive/2026-11-30-add-b2-hash-support/design.md → projects/aur-auto-update/src/aur_auto_update/constants/package.py
- `3. 更新流程` --references--> `PackageUpdater`  [INFERRED]
  openspec/changes/archive/2026-11-30-add-b2-hash-support/tasks.md → projects/aur-auto-update/src/aur_auto_update/services/package_updater.py
- `Context` --references--> `HashAlgorithmEnum`  [INFERRED]
  openspec/changes/archive/2026-11-30-add-b2-hash-support/design.md → projects/aur-auto-update/src/aur_auto_update/constants/package.py
- `1. 算法与配置层` --references--> `HashAlgorithmEnum`  [INFERRED]
  openspec/changes/archive/2026-11-30-add-b2-hash-support/tasks.md → projects/aur-auto-update/src/aur_auto_update/constants/package.py
- `关键约束` --references--> `AppConfig`  [INFERRED]
  .claude/rules/aur-metadata.md → projects/aur-metadata/src/aur_metadata/config.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **makepkg checksum / cache-busting rule cluster** — rules_source_alias_cache, rules_carch_in_source, rules_local_source_hash, rules_rolling_release_checksum, tool_makepkg [INFERRED 0.85]

## Communities (228 total, 92 thin omitted)

### Community 0 - "test_package_seeder.py"
Cohesion: 0.18
Nodes (15): sync_packages_from_config(), _cfg(), _get(), test_sync_creates_packages(), test_sync_cron_schedule(), test_sync_disabled_new_package(), test_sync_idempotent(), test_sync_keeps_orphan_packages() (+7 more)

### Community 1 - "PKGBUILDEditor"
Cohesion: 0.13
Nodes (3): PKGBUILDEditor, TestPKGBUILDEditorEdgeCases, TestPKGBUILDEditorGetters

### Community 3 - "test_schedule_service.py"
Cohesion: 0.09
Nodes (19): _build_service(), _cfg(), FakeScheduler, _pkg(), _svc(), test_build_trigger_cron(), test_build_trigger_cron_missing_expr_raises(), test_build_trigger_interval_deferred_has_future_start() (+11 more)

### Community 5 - ".load_from_yaml"
Cohesion: 0.13
Nodes (3): ConfigLoader, TestConfigLoader, TestHashAlgorithmValidation

### Community 6 - "package_seeder.py"
Cohesion: 0.15
Nodes (3): PackageVersion, Meta, get_parser_types()

### Community 7 - "package_service.py"
Cohesion: 0.16
Nodes (3): FakeParser, test_arch_value_from_enum(), test_arch_value_from_string()

### Community 8 - "AUR 打包实践指南"
Cohesion: 0.13
Nodes (15): AUR 打包实践指南, license [官方规范], pkgdesc [官方规范], provides 和 conflicts [推荐实践], Shell 补全 [推荐实践], source 声明 [推荐实践], .SRCINFO [官方规范], 代码质量 [推荐实践] (+7 more)

### Community 9 - "PackageUpdater"
Cohesion: 0.11
Nodes (3): _dispatch(), PackageUpdater, UpdateSummary

### Community 10 - "ApiParser"
Cohesion: 0.10
Nodes (5): ApiParser, TestApiParseDownloadUrls, TestApiParseSuccess, TestApiParseUrls, TestApiParseVersionFailures

### Community 11 - "json"
Cohesion: 0.11
Nodes (19): test_parsed_release_json_roundtrip(), TraeParser, _entry(), _payload(), test_default_region_is_cn(), test_parse_url_download_not_list(), test_parse_url_each_arch(), test_parse_url_region_not_present() (+11 more)

### Community 12 - "test_package_service.py"
Cohesion: 0.09
Nodes (23): PackageNotFoundError, make_qq_registry(), _service(), test_collect_version_fetch_failure_records_and_raises(), test_collect_version_new_version_inserts_row(), test_collect_version_now_info_has_empty_download_urls(), test_collect_version_now_throttled(), test_collect_version_now_unknown_package() (+15 more)

### Community 13 - "aur-packages"
Cohesion: 0.20
Nodes (9): Additional Conventions Beyond the Built-in Functions, aur-packages, 关键约定, 开发命令, 指令文件由 rulesync 生成, 提交规范, 添加新软件包, 禁止使用弃用功能 (+1 more)

### Community 14 - "db/__init__.py"
Cohesion: 0.14
Nodes (7): build_tortoise_config(), close_db(), get_db_url(), init_db(), _load_schema_sql(), _split_sql(), test_full_pipeline_with_real_schema_and_config()

### Community 16 - "get_parser"
Cohesion: 0.10
Nodes (13): get_parser(), test_get_parser_deb_with_urls_config(), test_get_parser_empty_config_is_no_arg(), test_get_parser_returns_new_instance(), test_get_parser_rule_deb_needs_no_version_config(), test_get_parser_rule_invalid_config_raises(), test_get_parser_rule_requires_version_config(), test_get_parser_rule_with_rules_config() (+5 more)

### Community 17 - "test_package_service_deb.py"
Cohesion: 0.08
Nodes (16): DebControlVersionMixin, FakeFetcher, test_get_parser_deb_with_config(), _deb_service(), _DynamicDebParser, _make_deb_package(), _registry(), test_collect_deb_bad_structure_records_and_raises() (+8 more)

### Community 18 - "Fetcher"
Cohesion: 0.10
Nodes (10): _payload(), test_parse_url_accepts_string_arch(), test_parse_url_loongarch_as_plain_string(), test_parse_url_missing_arm_field(), test_parse_url_non_str_deb_value(), test_parse_url_unsupported_arch(), test_parse_url_x64_as_plain_string(), test_urls_share_single_parse() (+2 more)

### Community 19 - "AppImage 解包"
Cohesion: 0.33
Nodes (6): AppImage 依赖分析 [推荐实践], AppImage 解包, AppRun 启动问题 [推荐实践], 捆绑库冲突与 LD_PRELOAD [推荐实践], 清理冗余文件 [推荐实践], 解包流程 [推荐实践]

### Community 20 - "Electron 直装（tarball）"
Cohesion: 0.33
Nodes (6): Electron 直装（tarball）, source 文件排除 [项目约定], SUID sandbox [项目约定], 启动脚本 [项目约定], 完整示例, 构建选项 [项目约定]

### Community 21 - "类型注解规范"
Cohesion: 0.40
Nodes (4): 使用 3.13+ 语法, 基本规则, 类型检查, 类型注解规范

### Community 23 - "deb 解包"
Cohesion: 0.40
Nodes (5): deb 解包, 内部结构 [推荐实践], 捆绑库处理 [推荐实践], 清理冗余文件 [推荐实践], 解包与清理 [推荐实践]

### Community 24 - "DLAGENTS 自定义下载代理 [推荐实践]"
Cohesion: 0.40
Nodes (5): DLAGENTS 自定义下载代理 [推荐实践], 参考, 常见陷阱, 格式与变量, 示例：URL 签名（linuxqq-nt）

### Community 27 - "源码编译"
Cohesion: 0.40
Nodes (5): strip 与 debug 包 [推荐实践], VCS 包 [推荐实践], 构建标志 [推荐实践], 构建流程 [官方规范], 源码编译

### Community 29 - "linuxqq-get-url.sh"
Cohesion: 0.70
Nodes (4): _fetch_route_cookie(), _resolve_deb_url(), linuxqq-get-url.sh script, _sign_url()

### Community 30 - "structure/"
Cohesion: 0.40
Nodes (4): structure/, 命名, 添加新包快照, 用途

### Community 31 - "版本 [官方规范]"
Cohesion: 0.50
Nodes (4): epoch, pkgrel, pkgver, 版本 [官方规范]

### Community 32 - "依赖 [官方规范]"
Cohesion: 0.50
Nodes (4): 依赖 [官方规范], 虚拟包 [推荐实践], 运行时加载依赖 [推荐实践], 预编译二进制包的依赖分析 [推荐实践]

### Community 34 - "linuxqq.sh"
Cohesion: 0.50
Nodes (3): QQ_DEFAULT_FLAGS, QQ_USER_FLAGS, linuxqq.sh script

### Community 35 - "navicat17-premium-zh-cn"
Cohesion: 0.50
Nodes (3): Feedback, Install, navicat17-premium-zh-cn

### Community 36 - "trae-sg"
Cohesion: 0.50
Nodes (3): Feedback, Install, trae-sg

### Community 37 - "trae-us"
Cohesion: 0.50
Nodes (3): Feedback, Install, trae-us

### Community 38 - "keep-alive.yml"
Cohesion: 0.12
Nodes (15): runs-on, steps, GITHUB_TOKEN, jobs, alive, name, on, schedule (+7 more)

### Community 39 - "test_package_updater_checksums.py"
Cohesion: 0.12
Nodes (9): Downloader, DownloadResult, _FakeDownloader, _parsed(), test_get_checksums_falls_back_to_urls(), test_get_checksums_no_url_skips_arch(), test_get_checksums_partial_arch_without_url_fails(), test_get_checksums_prefers_download_urls() (+1 more)

### Community 40 - "zen-browser-twilight.sh"
Cohesion: 0.50
Nodes (3): MOZ_APP_LAUNCHER, zen-browser-twilight.sh script, ZEN_USER_FLAGS

### Community 41 - "test_base_parser.py"
Cohesion: 0.13
Nodes (12): _Concrete, test_cache_bad_json_not_reparsed(), test_cache_hits_same_response_object(), test_cache_invalidates_on_new_response(), test_invalid_json_logged_as_structure_change(), test_log_structure_change_format(), test_log_structure_change_non_str_repr(), test_log_structure_change_snippet_truncated() (+4 more)

### Community 44 - "test_rule_parser.py"
Cohesion: 0.08
Nodes (31): RuleParser, _rule(), _rustmusic_parser(), _static_urls(), _structure_changed(), test_css_selector(), test_first_false_joins_all_hits(), test_invalid_url_rule_raises() (+23 more)

### Community 47 - "AUR 包已知问题"
Cohesion: 0.20
Nodes (10): AUR 包已知问题, deb 数据层压缩格式不固定, makepkg 缓存冲突, Navicat（navicat17-premium-zh-cn）, tarball 内包含冗余文件, Trae 系列（trae / trae-sg / trae-us / trae-cn）, 修改本地源文件后 hash 不匹配, 捆绑 GCC 运行时库导致 ckg 索引崩溃 (+2 more)

### Community 49 - "update-packages.yml"
Cohesion: 0.06
Nodes (30): env, AUR_EMAIL, AUR_USERNAME, GIT_AUTHOR_EMAIL, GIT_AUTHOR_NAME, packages, name, on (+22 more)

### Community 53 - "trae"
Cohesion: 0.50
Nodes (3): Feedback, Install, trae

### Community 54 - "aur-metadata/AGENTS.md"
Cohesion: 0.50
Nodes (3): aur-metadata 成员约定, 开发命令, 目录结构

### Community 59 - "linuxqq-nt"
Cohesion: 0.50
Nodes (3): Feedback, Install, linuxqq-nt

### Community 62 - "zen-browser-twilight-bin"
Cohesion: 0.50
Nodes (3): Feedback, Install, zen-browser-twilight-bin

### Community 63 - "test_api_packages.py"
Cohesion: 0.20
Nodes (14): refresh_package(), _info(), _svc_pkg(), _svc_refresh(), _svc_sched(), test_get_package_data_not_ready(), test_get_package_not_found(), test_get_package_success() (+6 more)

### Community 64 - "rule.py"
Cohesion: 0.22
Nodes (4): _build_rule(), _build_rules(), _sorted_kinds(), _validate_expr_syntax()

### Community 65 - "generate_download_filename"
Cohesion: 0.10
Nodes (8): extract_extension_from_url(), extract_filename_from_url(), generate_download_filename(), _sanitize_component(), TestExtractExtensionFromUrl, TestExtractFilenameFromUrl, TestFilenameSanitization, TestGenerateDownloadFilename

### Community 80 - "ADDED Requirements"
Cohesion: 0.14
Nodes (13): ADDED Requirements, Purpose, Requirement: 支持的哈希算法集合, Requirement: 校验和字段名派生, Requirement: 算法的选择优先级, Scenario: 使用受支持的算法, Scenario: 包级未配置, Scenario: 包级覆盖全局默认 (+5 more)

### Community 81 - "Requirement: 支持的哈希算法集合"
Cohesion: 0.14
Nodes (13): checksum-algorithm Specification, Purpose, Requirement: 支持的哈希算法集合, Requirement: 校验和字段名派生, Requirement: 算法的选择优先级, Requirements, Scenario: 使用受支持的算法, Scenario: 包级未配置 (+5 more)

### Community 82 - "test_app_integration.py"
Cohesion: 0.22
Nodes (4): _config(), _package(), test_lifespan_assembles_services_and_seeds(), test_openapi_version_from_package_metadata()

### Community 83 - "test_cli_healthcheck.py"
Cohesion: 0.27
Nodes (7): _healthcheck(), _serve(), test_healthcheck_fails_on_http_error_status(), test_healthcheck_fails_on_non_zero_business_code(), test_healthcheck_fails_when_body_is_not_our_api(), test_healthcheck_fails_when_nothing_listens(), test_healthcheck_ready_on_business_success()

### Community 84 - "aur_metadata/cli.py"
Cohesion: 0.16
Nodes (6): _app_version(), _configure_logging(), create_app(), _debug_extract(), _run(), main()

### Community 85 - "with"
Cohesion: 0.05
Nodes (45): name, needs, runs-on, steps, concurrency, cancel-in-progress, group, env (+37 more)

### Community 86 - "PackageConfig"
Cohesion: 0.16
Nodes (3): PackageConfig, TestPackageConfig, TestPackageConfigUnknownArch

### Community 87 - "compare_versions"
Cohesion: 0.17
Nodes (4): compare_versions(), parse_version(), TestCompareVersions, TestParseVersion

### Community 88 - "Package"
Cohesion: 0.07
Nodes (8): lifespan(), Package, Meta, load_registry_from_db(), _parse_package_id(), ScheduleService, _task_id(), test_loads_valid_packages()

### Community 89 - "_make_fetcher"
Cohesion: 0.16
Nodes (6): _make_fetcher(), test_no_retry_on_client_error_status(), test_retry_exhausted_returns_none(), test_retry_on_503_then_success(), test_retry_transient_then_success(), handler()

### Community 91 - "openspec/config.yaml"
Cohesion: 0.17
Nodes (11): guidance, guidance, context, operations, apply, archive, rules, proposal (+3 more)

### Community 92 - "steps"
Cohesion: 0.08
Nodes (27): name, runs-on, steps, name, runs-on, steps, concurrency, cancel-in-progress (+19 more)

### Community 93 - "二、aur-metadata 修复清单"
Cohesion: 0.17
Nodes (11): build, container_name, dns, image, ports, restart, volumes, context (+3 more)

### Community 94 - "test_pkgbuild_editor.py"
Cohesion: 0.12
Nodes (3): pkgbuild(), TestNewlineInjectionGuard, TestPKGBUILDEditorUpdate

### Community 95 - "aur-packages"
Cohesion: 0.22
Nodes (8): aur-packages, 关键约定, 开发命令, 指令文件由 rulesync 生成, 提交规范, 添加新软件包, 禁止使用弃用功能, 规格驱动变更（OpenSpec）

### Community 96 - "with"
Cohesion: 0.11
Nodes (18): with, assets, commit_email, commit_message, commit_username, flags, include-hidden-files, merge-multiple (+10 more)

### Community 97 - "PKGBUILD 打包规范（要点）"
Cohesion: 0.33
Nodes (5): PKGBUILD 打包规范（要点）, source 声明, 依赖, 校验和, 版本与字段

### Community 98 - "注释规范"
Cohesion: 0.33
Nodes (5): 注释规范, 示例, 自检, 规则, 风格细节

### Community 99 - "PKGBUILD 打包规范（要点）"
Cohesion: 0.33
Nodes (5): PKGBUILD 打包规范（要点）, source 声明, 依赖, 校验和, 版本与字段

### Community 105 - ".collect_hashes"
Cohesion: 0.16
Nodes (12): GithubSourceConfig, _pkg(), _service(), test_fixed_tag_url(), test_forbidden_not_retried(), test_github_headers_and_token(), test_missing_asset_fails(), test_non_retryable_status_fails() (+4 more)

### Community 106 - "CollectThrottledError"
Cohesion: 0.18
Nodes (6): test_invalid_rule_raises(), test_zen_missing_name_returns_none(), test_zen_url_rules_target_linux_tarballs(), test_zen_version_falls_back_without_date(), test_zen_version_joins_date_suffix(), _zen_parser()

### Community 107 - "ParsedPackage"
Cohesion: 0.09
Nodes (8): Fetcher, ParsedPackage, _extract_asset_urls(), _extract_version(), GithubReleaseService, PackageVersionProvider, _FakeGithub, test_provider_accepts_real_fetcher()

### Community 108 - "package_service.py"
Cohesion: 0.10
Nodes (11): ArchEnum, BaseParser, PackageFileVersionParser, PackageEntry, PackageRegistry, _entry(), test_entry_holds_parser_instance(), test_entry_is_frozen() (+3 more)

### Community 112 - "package_updater.py"
Cohesion: 0.17
Nodes (3): ArchEnum, HashAlgorithmEnum, _Hash

### Community 113 - "httpx"
Cohesion: 0.13
Nodes (10): _response(), test_extract_message_from_error_body(), test_fetch_text_network_error_retried(), test_fetch_text_no_retry_when_max_retries_zero(), test_fetch_text_permanent_error_no_retry(), test_fetch_text_retryable_exhausted(), test_fetch_text_retryable_then_success(), test_fetch_text_success() (+2 more)

### Community 114 - "aur-metadata/tests/test_config.py"
Cohesion: 0.28
Nodes (7): test_default_from_member_dir(), test_default_from_repo_root(), test_default_missing_lists_candidates(), test_env_var_beats_default(), test_explicit_arg_beats_env(), test_load_packages_default_from_repo_root(), _write()

### Community 115 - "PackageService"
Cohesion: 0.07
Nodes (3): PackageService, _utcnow(), _VersionSnapshot

### Community 116 - "calculate_file_hash"
Cohesion: 0.22
Nodes (5): _orca_parser(), test_orca_url_rule_returns_none_when_asset_missing(), test_orca_url_rules_pick_deb_over_lookalike_assets(), test_orca_version_regex_rejects_malformed_tag(), test_orca_version_strips_tag_prefix()

### Community 117 - "禁止使用弃用功能"
Cohesion: 0.40
Nodes (4): 与版本约束的配合, 判断标准, 发现弃用代码时, 禁止使用弃用功能

### Community 118 - "DebParser"
Cohesion: 0.12
Nodes (7): DebParser, test_parse_url_from_config(), test_parse_url_unknown_arch_warns_and_none(), test_parse_version_always_none(), test_urls_canonical_keys_passthrough(), test_urls_deb_arch_aliases_normalized(), test_version_from_package_head_bad_structure()

### Community 119 - "PackageService"
Cohesion: 0.17
Nodes (3): PackageInfo, FakePackageService, FakeScheduleService

### Community 120 - "ConfigLoader"
Cohesion: 0.21
Nodes (13): aarch64, x86_64, assets, repo, tag, version, github, github (+5 more)

### Community 121 - "rule.py"
Cohesion: 0.10
Nodes (20): with, assets, cache-dependency-glob, commit_email, commit_message, commit_username, enable-cache, flags (+12 more)

### Community 123 - "aur_metadata/config.py"
Cohesion: 0.14
Nodes (13): 关键约束, 关键约束, DatabaseConfig, GithubConfig, HttpConfig, load_config(), QQConfig, _resolve_path() (+5 more)

### Community 124 - "FakeFetcher"
Cohesion: 0.14
Nodes (14): API 路由文档, `PackageInfo`, `PackageList`, 业务码, 列出所有已注册包, 定时采集与数据库, 成功响应, 手动触发采集并落库 (+6 more)

### Community 125 - "_make_downloader"
Cohesion: 0.14
Nodes (4): _make_downloader(), TestBuildBaseArgs, TestStaleFileCleanup, TestUrlSafety

### Community 127 - "test_response.py"
Cohesion: 0.11
Nodes (9): PackageList, _client_with(), endpoint(), test_api_response_generic_roundtrip(), test_biz_error_carries_code_and_message(), test_error_code_to_http_status_mapping(), test_handler_maps_each_biz_error_status(), test_success_envelope() (+1 more)

### Community 129 - "AUR 包自动更新工具"
Cohesion: 0.25
Nodes (8): AUR 包自动更新工具, 开发, 快速开始, 技术栈, 支持的包, 特性, 许可证, 贡献

### Community 130 - "注释规范"
Cohesion: 0.33
Nodes (5): 注释规范, 示例, 自检, 规则, 风格细节

### Community 132 - "Proposal"
Cohesion: 0.25
Nodes (7): Capabilities, Impact, Modified Capabilities, New Capabilities, Proposal, What Changes, Why

### Community 133 - "贡献指南"
Cohesion: 0.40
Nodes (5): Commit 规范, 分支策略, 提交流程, 添加新软件包, 贡献指南

### Community 134 - "PackageInfo"
Cohesion: 0.18
Nodes (11): if, name, needs, runs-on, jobs, commit, update, changed_packages (+3 more)

### Community 135 - "pytest"
Cohesion: 0.11
Nodes (14): DebParseError, parse_deb_control_version(), _version_from_control_tar(), build_deb(), test_version_from_package_head_success(), test_parse_accepts_trailing_bytes(), test_parse_bad_magic(), test_parse_control_member_missing_in_tar() (+6 more)

### Community 136 - "z-code"
Cohesion: 0.50
Nodes (3): Feedback, Install, z-code

### Community 137 - "_Hash"
Cohesion: 0.31
Nodes (11): steps, GITHUB_TOKEN, steps, steps, env, id, if, name (+3 more)

### Community 140 - "load_registry_from_db"
Cohesion: 0.29
Nodes (6): base_url, packages, settings, api, hash_algorithm, ignore_ssl_errors

### Community 141 - ".parse_version"
Cohesion: 0.33
Nodes (6): arch, enable, name, pkgbuild, update_source_url, bt-dualboot-ng

### Community 142 - ".version_from_package_head"
Cohesion: 0.33
Nodes (6): connections, max_retries, retry_wait, show_progress, timeout, download

### Community 143 - "test_rule_deb_parser_version_from_package_head"
Cohesion: 0.33
Nodes (6): arch, enable, name, pkgbuild, update_source_url, linuxqq-nt

### Community 145 - "navicat"
Cohesion: 0.33
Nodes (6): arch, enable, name, pkgbuild, update_source_url, navicat

### Community 147 - "orca-ide"
Cohesion: 0.33
Nodes (6): arch, enable, name, pkgbuild, update_source_url, orca-ide

### Community 149 - "rustmusic"
Cohesion: 0.33
Nodes (6): rustmusic, arch, enable, name, pkgbuild, update_source_url

### Community 150 - "trae"
Cohesion: 0.33
Nodes (6): trae, arch, enable, name, pkgbuild, update_source_url

### Community 151 - "trae-cn"
Cohesion: 0.33
Nodes (6): trae-cn, arch, enable, name, pkgbuild, update_source_url

### Community 152 - "trae-sg"
Cohesion: 0.33
Nodes (6): trae-sg, arch, enable, name, pkgbuild, update_source_url

### Community 160 - "添加新软件包"
Cohesion: 0.40
Nodes (5): 添加新软件包, 第 1 步：编写 PKGBUILD, 第 2 步：注册元数据采集, 第 3 步：配置 updater, 验证

### Community 161 - "aur-metadata"
Cohesion: 0.17
Nodes (10): aur-metadata, Docker 部署, 使用, 使用已发布镜像, 开发, 技术栈, 数据持久化, 本地构建镜像 (+2 more)

### Community 162 - "trae-us"
Cohesion: 0.33
Nodes (6): trae-us, arch, enable, name, pkgbuild, update_source_url

### Community 163 - "z-code"
Cohesion: 0.33
Nodes (6): z-code, arch, enable, name, pkgbuild, update_source_url

### Community 164 - "zen-browser"
Cohesion: 0.33
Nodes (6): zen-browser, arch, enable, name, pkgbuild, update_source_url

### Community 166 - "test_package_version_provider.py"
Cohesion: 0.18
Nodes (8): _FakeFetcher, _pkg(), _provider(), test_fallback_failure_returns_none(), test_metadata_failure_falls_back_when_github_configured(), test_metadata_parse_failure_falls_back(), test_metadata_success_skips_github(), test_non_github_package_does_not_fall_back()

### Community 170 - "packages.py"
Cohesion: 0.22
Nodes (4): get_package_service(), get_schedule_service(), BizError, ErrorCode

### Community 171 - "test_fetcher_head.py"
Cohesion: 0.19
Nodes (7): _make_fetcher(), test_fetch_head_404_returns_none(), test_fetch_head_invalid_max_bytes_raises(), test_fetch_head_reads_prefix_and_sends_range(), handler(), test_fetch_head_retry_transient_then_success(), test_fetch_head_short_body_returns_all()

### Community 172 - ".fetch_head"
Cohesion: 0.17
Nodes (4): _describe_http_error(), _attempt(), _is_retryable(), _with_github_auth()

### Community 177 - "push-to-aur"
Cohesion: 0.22
Nodes (10): strategy, push-to-aur, package, if, name, needs, runs-on, strategy (+2 more)

### Community 178 - "Tasks"
Cohesion: 0.12
Nodes (13): Context, Decisions, Design, Goals / Non-Goals, Migration Plan, Risks / Trade-offs, 1. 算法与配置层, 2. PKGBUILD 读写层 (+5 more)

### Community 180 - "禁止使用弃用功能"
Cohesion: 0.40
Nodes (4): 与版本约束的配合, 判断标准, 发现弃用代码时, 禁止使用弃用功能

### Community 181 - "generate-srcinfo"
Cohesion: 0.40
Nodes (5): if, name, needs, runs-on, generate-srcinfo

### Community 182 - "get_package"
Cohesion: 0.20
Nodes (5): get_package(), list_packages(), reload_packages(), ApiResponse, success()

### Community 184 - "AppConfig"
Cohesion: 0.10
Nodes (3): AppConfig, QQParser, test_sign_url_reuses_cache_within_ttl()

### Community 187 - "aur_auto_update/config.py"
Cohesion: 0.12
Nodes (5): ApiSettings, DownloadSettings, Settings, _validate_hash_algorithm(), VersionRule

### Community 188 - "类型注解规范"
Cohesion: 0.40
Nodes (4): 使用 3.13+ 语法, 基本规则, 类型检查, 类型注解规范

### Community 189 - "_zcode_parser"
Cohesion: 0.15
Nodes (7): RuleDebParser, test_rule_deb_parser_version_from_package_head(), test_rule_deb_parser_version_rule_not_required(), test_zcode_url_rule_fails_on_renamed_artifact(), test_zcode_url_rules_extract_both_archs(), test_zcode_version_from_package_head(), _zcode_parser()

### Community 190 - "rustmusic"
Cohesion: 0.50
Nodes (3): Feedback, Install, rustmusic

### Community 194 - "response.py"
Cohesion: 0.21
Nodes (7): _envelope(), register_exception_handlers(), _handle_biz_error(), _handle_unhandled(), _handle_validation_error(), test_envelope_shape(), test_unhandled_exception_returns_500()

### Community 196 - "load_packages"
Cohesion: 0.33
Nodes (10): load_packages(), test_load_allows_explicit_empty_packages(), test_load_cron_schedule(), test_load_default_packages_file(), test_load_parses_fields_with_defaults(), test_load_rejects_bad_field_types(), test_load_rejects_duplicate_name_and_unknown_key(), test_load_rejects_missing_packages_key() (+2 more)

### Community 197 - "make_package"
Cohesion: 0.15
Nodes (4): _clean_config_env(), db(), make_package(), qq_response()

### Community 198 - "openspec-explore/SKILL.md"
Cohesion: 0.17
Nodes (11): Check for context, Ending Discovery, Guardrails, Handling Different Entry Points, OpenSpec Awareness, Planning a Change, The Stance, What You Don't Have To Do (+3 more)

### Community 199 - "Doing a step without its skill"
Cohesion: 0.20
Nodes (9): Doing a step without its skill, openspec-apply-change, openspec-archive-change, openspec-bulk-archive-change, openspec-explore, openspec-onboard, openspec-propose, openspec-new-change, openspec-continue-change, openspec-ff-change, openspec-sync-specs, openspec-update-change (+1 more)

### Community 200 - "push-to-aur"
Cohesion: 0.22
Nodes (10): strategy, push-to-aur, package, if, name, needs, runs-on, strategy (+2 more)

### Community 201 - "PackageConfig"
Cohesion: 0.22
Nodes (3): PackageConfig, _definition_fields(), _validate()

### Community 203 - "steps"
Cohesion: 0.50
Nodes (8): steps, steps, steps, steps, id, name, run, uses

### Community 204 - ".version_from_package_head"
Cohesion: 0.25
Nodes (3): normalize_deb_version(), test_normalize_deb_version(), test_parse_control_version_all_compressions()

### Community 205 - "Answers to common questions"
Cohesion: 0.29
Nodes (6): Answers to common questions, Checking things, Setting things up, Something is wrong, Stores, Where things live

### Community 206 - "jobs"
Cohesion: 0.29
Nodes (7): jobs, setup, count, packages, name, outputs, runs-on

### Community 207 - "禁止使用弃用功能"
Cohesion: 0.40
Nodes (4): 与版本约束的配合, 判断标准, 发现弃用代码时, 禁止使用弃用功能

### Community 209 - "commit"
Cohesion: 0.40
Nodes (5): if, name, needs, runs-on, commit

### Community 210 - "generate-srcinfo"
Cohesion: 0.40
Nodes (5): if, name, needs, runs-on, generate-srcinfo

### Community 211 - "aur-auto-update"
Cohesion: 0.40
Nodes (4): aur-auto-update, 使用, 前置依赖, 模块结构

### Community 212 - "aur-metadata 成员约定"
Cohesion: 0.50
Nodes (3): aur-metadata 成员约定, 开发命令, 目录结构

### Community 213 - "orca-ide"
Cohesion: 0.50
Nodes (3): Feedback, Install, orca-ide

### Community 216 - "aur-metadata 成员约定"
Cohesion: 0.50
Nodes (3): aur-metadata 成员约定, 开发命令, 目录结构

## Knowledge Gaps
- **33 isolated node(s):** `QQ_DEFAULT_FLAGS`, `QQ_USER_FLAGS`, `LD_PRELOAD`, `TRAE_USER_FLAGS`, `TRAE_USER_FLAGS` (+28 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 1136 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **92 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `API 路由文档` connect `FakeFetcher` to `aur-metadata`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._
- **Are the 7 inferred relationships involving `PKGBUILDEditor` (e.g. with `PackageUpdater` and `TestNewlineInjectionGuard`) actually correct?**
  _`PKGBUILDEditor` has 7 INFERRED edges - model-reasoned connections that need verification._
- **What connects `QQ_DEFAULT_FLAGS`, `QQ_USER_FLAGS`, `LD_PRELOAD` to the rest of the system?**
  _33 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `PKGBUILDEditor` be split into smaller, more focused modules?**
  _Cohesion score 0.1349206349206349 - nodes in this community are weakly interconnected._
- **Why does `PackageInfo` connect `PackageService` to `packages.py`, `package_service.py`, `test_package_service.py`, `PackageService`, `get_package`, `.collect_version`, `FakeFetcher`, `test_api_packages.py`, `test_response.py`?**
  _High betweenness centrality (0.058) - this node is a cross-community bridge._
- **Are the 18 inferred relationships involving `PackageService` (e.g. with `get_package_service()` and `Fetcher`) actually correct?**
  _`PackageService` has 18 INFERRED edges - model-reasoned connections that need verification._
- **Should `test_schedule_service.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09131205673758866 - nodes in this community are weakly interconnected._