"""配置文件加载模块"""

import logging
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from aur_auto_update.constants import ArchEnum, HashAlgorithmEnum

logger = logging.getLogger(__name__)

# 合法的 hash 算法取值（配置加载期 fail-fast：配错算法会让 sums 字段静默 no-op）
_VALID_ALGORITHMS: frozenset[str] = frozenset(a.value for a in HashAlgorithmEnum)


def _validate_hash_algorithm(value: str) -> str:
    """校验并归一化 hash 算法配置值，非法抛 ValueError。

    规范声明算法标识不区分大小写，归一化为小写后再用于派生 ``<algo>sums`` 字段。
    """
    normalized = value.lower()
    if normalized not in _VALID_ALGORITHMS:
        raise ValueError(
            f"未知 hash 算法: {value!r}，支持的算法: {sorted(_VALID_ALGORITHMS)}"
        )
    return normalized


class DownloadSettings(BaseModel):
    """下载配置（下载安装包计算校验和时使用）"""

    model_config = ConfigDict(extra="ignore")

    max_retries: int = 3
    retry_wait: int = 1
    timeout: int = 60
    connections: int = 16
    show_progress: bool = True


class ApiSettings(BaseModel):
    """metadata API 配置"""

    model_config = ConfigDict(extra="ignore")

    base_url: str


class NotificationChannelSettings(BaseModel):
    """一个告警渠道实例。

    ``type`` 对应 ``aur-notify`` 渠道注册表里的类型（如 ``email`` / ``bark``），
    ``options`` 原样交给该渠道的工厂；字段名随渠道而定，由共享库校验必填项。
    敏感字段（密码、设备标识）可用环境变量 ``AUR_NOTIFY_<TYPE>_<FIELD>`` 覆盖。
    """

    model_config = ConfigDict(extra="forbid")

    type: str
    options: dict[str, Any] = Field(default_factory=dict)

    @field_validator("type")
    @classmethod
    def _check_type_non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("notifications.type 不可为空")
        return value.strip()


class NotificationsSettings(BaseModel):
    """告警配置；整段缺省即不投递。

    ``cooldown_seconds`` 为同一来源同一条错误的最小投递间隔。更新工具一次运行
    最多发一条汇总，常驻服务需要靠它避免告警风暴。
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    cooldown_seconds: float = Field(default=1800.0, ge=0)
    channels: list[NotificationChannelSettings] = Field(default_factory=list)


class Settings(BaseModel):
    """全局配置"""

    model_config = ConfigDict(extra="ignore")

    hash_algorithm: str = HashAlgorithmEnum.B2.value
    api: ApiSettings
    download: DownloadSettings = Field(default_factory=DownloadSettings)
    notifications: NotificationsSettings = Field(default_factory=NotificationsSettings)
    # 忽略 SSL 证书校验错误（自签名/过期证书的 metadata API 或上游下载源），
    # 同时作用于 httpx 客户端与 aria2c 下载。仅建议在受控环境中开启
    ignore_ssl_errors: bool = False

    @field_validator("hash_algorithm")
    @classmethod
    def _check_hash_algorithm(cls, value: str) -> str:
        return _validate_hash_algorithm(value)


class VersionRule(BaseModel):
    """GitHub release 的版本提取规则。

    ``source`` 指定从 release JSON 的哪个字段取原始值（``tag_name`` / ``name``），
    ``regex`` 提取版本，``group`` 取捕获组或 ``template`` 拼接多个捕获组。
    多条规则按顺序 fallback（如 zen 的「带日期」与「纯版本号」两种形态）。
    """

    model_config = ConfigDict(extra="ignore")

    source: str = "tag_name"
    regex: str
    group: int = 0
    template: str | None = None

    @field_validator("source")
    @classmethod
    def _check_source(cls, value: str) -> str:
        if value not in ("tag_name", "name", "body"):
            raise ValueError(f"version.source 必须为 tag_name、name 或 body，得到 {value!r}")
        return value

    @field_validator("group")
    @classmethod
    def _check_group(cls, value: int) -> int:
        if value < 0:
            raise ValueError(f"version.group 必须为非负整数，得到 {value}")
        return value

    @model_validator(mode="after")
    def _check_group_template(self) -> "VersionRule":
        if self.template is not None and self.group != 0:
            raise ValueError("version.group 与 version.template 不可同填")
        # 构造期编译并试格式化，配置错误在加载时暴露而非运行时静默空值
        compiled = re.compile(self.regex)
        if self.template is None:
            if self.group > compiled.groups:
                raise ValueError(
                    f"version.group {self.group} 超出 regex 捕获组数 {compiled.groups}"
                )
        else:
            try:
                self.template.format(*([""] * compiled.groups))
            except (IndexError, KeyError, ValueError) as e:
                raise ValueError(f"version.template 与 regex 捕获组数不匹配: {e}") from e
        return self


class GithubSourceConfig(BaseModel):
    """GitHub 来源包的回退解析配置。

    仅在 metadata API 请求失败时启用；``assets`` 为架构 → asset 匹配规则：
    以 ``*`` 开头表示后缀匹配，否则按完整文件名匹配。架构键须覆盖
    ``PackageConfig.get_supported_archs()``。
    """

    model_config = ConfigDict(extra="ignore")

    repo: str
    # GitHub release 的 tag；为空且未开启 prerelease 时表示 /releases/latest
    tag: str | None = None
    # true：取 releases 列表中最新的预发布（prerelease=true 且非 draft），与 tag 互斥
    prerelease: bool = False
    # prerelease 选择时排除的 tag（如滚动覆盖的 nightly，它有独立的包）
    exclude_tags: list[str] = Field(default_factory=list)
    version: list[VersionRule] = Field(min_length=1)
    assets: dict[str, str]

    @field_validator("version", mode="before")
    @classmethod
    def _wrap_single_rule(cls, value: object) -> object:
        """允许单条规则写成表、多条写成表数组"""
        if isinstance(value, dict):
            return [value]
        return value

    @field_validator("repo")
    @classmethod
    def _check_repo(cls, value: str) -> str:
        if value.count("/") != 1 or not all(value.split("/")):
            raise ValueError(f"github.repo 须为 owner/repo 形式，得到 {value!r}")
        return value

    @model_validator(mode="after")
    def _check_prerelease_options(self) -> "GithubSourceConfig":
        if self.prerelease and self.tag:
            raise ValueError("github.prerelease 与 github.tag 互斥")
        if self.exclude_tags and not self.prerelease:
            raise ValueError("github.exclude_tags 仅在 prerelease 为 true 时有意义")
        return self


class VcsSourceConfig(BaseModel):
    """VCS 来源包的配置：版本由远端仓库的提交标识决定。

    ``repo`` 为完整克隆 URL（与 PKGBUILD 的 source 一致），``ref`` 可以是分支
    （如 ``refs/heads/main``）或 tag，默认远端 HEAD。``short_sha_length`` 决定
    比对与写入 PKGBUILD 的短 SHA 位数，必须与 PKGBUILD 中 ``pkgver()`` 使用的
    位数一致，否则每次检查都会判定为有新版本。
    """

    model_config = ConfigDict(extra="ignore")

    repo: str
    ref: str = "HEAD"
    short_sha_length: int = Field(default=7, ge=4, le=40)

    @field_validator("repo", "ref")
    @classmethod
    def _check_non_blank(cls, value: str, info: ValidationInfo) -> str:
        if not value.strip():
            raise ValueError(f"vcs.{info.field_name} 不可为空")
        return value


class PackageConfig(BaseModel):
    """单个包的配置。

    ``name`` 为 ``aur-metadata`` 中注册的包名（用于拼接 API 查询 URL）。
    ``github`` 可选：配置后该包在 metadata 请求失败时回退到本地 GitHub
    release 解析。``vcs`` 可选：配置后该包按 VCS 包处理，完全不请求 metadata。
    """

    model_config = ConfigDict(extra="ignore")

    name: str
    pkgbuild: str
    arch: list[str] = Field(default_factory=list)
    update_source_url: bool = Field(default=True)
    enable: bool = Field(default=True)
    hash_algorithm: str | None = None
    github: GithubSourceConfig | None = None
    vcs: VcsSourceConfig | None = None

    @model_validator(mode="after")
    def _check_vcs_github_exclusive(self) -> "PackageConfig":
        """vcs 与 github 互斥。

        两者都声明「版本来自哪里」，同时存在时结果取决于代码执行顺序；
        且 VCS 包没有发布产物，github 的 release 资产对它没有意义。
        """
        if self.vcs is not None and self.github is not None:
            raise ValueError(
                f"包 {self.name}: vcs 与 github 互斥，只能配置其中一个"
            )
        return self

    @model_validator(mode="after")
    def _check_github_assets_cover_archs(self) -> "PackageConfig":
        """github.assets 必须覆盖 arch 清单。

        回退路径缺任一架构的 asset 就只能整体放弃该包；若等到 metadata 宕机时
        才发现，等于回退在最需要它的场景失效。此处启动即失败。
        """
        if self.github is None:
            return self
        missing: list[str] = [a for a in self.arch if a not in self.github.assets]
        if missing:
            raise ValueError(
                f"包 {self.name}: github.assets 缺少架构 {missing}"
                f"（arch 为 {self.arch}）"
            )
        return self

    @field_validator("hash_algorithm")
    @classmethod
    def _check_hash_algorithm(cls, value: str | None) -> str | None:
        return value if value is None else _validate_hash_algorithm(value)

    def get_supported_archs(self) -> list[ArchEnum]:
        """将字符串架构列表转换为 ArchEnum 列表"""
        supported_archs = []
        for arch_str in self.arch:
            for arch_enum in ArchEnum:
                if arch_enum.value == arch_str:
                    supported_archs.append(arch_enum)
                    break
            else:
                logger.warning("未知的架构标识: %s", arch_str)
        return supported_archs

    def get_effective_hash_algorithm(self, default: str) -> str:
        """获取生效的哈希算法（包级覆盖 > 全局默认）"""
        return self.hash_algorithm if self.hash_algorithm else default


class ConfigLoader(BaseModel):
    """配置加载器，管理全局设置和包配置

    ``base_dir`` 为配置文件所在目录，配置内的相对路径（如 ``pkgbuild``）
    均以该目录为基准解析。
    """

    model_config = ConfigDict(extra="ignore")

    settings: Settings
    packages: dict[str, PackageConfig] = Field(default_factory=dict)
    # 不参与序列化，仅用于配置内相对路径的解析
    base_dir: Path = Field(exclude=True)

    @classmethod
    def load_from_yaml(cls, filepath: str | Path = "config.yaml") -> "ConfigLoader":
        """从 YAML 文件加载配置

        Args:
            filepath: 配置文件路径；相对路径相对当前工作目录解析

        Returns:
            加载完成的 ConfigLoader，``base_dir`` 为配置文件所在目录
        """
        path = Path(filepath)
        with path.open(encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if data is None:
            raise ValueError(f"配置文件为空: {path}")
        return cls(**data, base_dir=path.resolve().parent)
