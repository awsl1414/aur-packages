"""load_packages 结构校验测试"""

from pathlib import Path

import pytest

from aur_metadata.config import PackageConfig, load_packages
from tests.fakes import DEFAULT_PACKAGE_NAMES

_PROJECT_ROOT = Path(__file__).resolve().parent.parent



def _write_config(tmp_path: Path, content: str) -> Path:
    path: Path = tmp_path / "packages.toml"
    path.write_text(content, encoding="utf-8")
    return path


def test_load_default_packages_file() -> None:
    """仓库默认 packages.toml 必须始终可加载且包集合符合预期（防配置回退）。

    逐一断言各 trae 的 region：[[packages]] 的子表按 TOML 语义绑定到最近的
    条目，条目顺序被打乱时会静默挂错包，靠这里的断言兜底。
    """
    packages: list[PackageConfig] = load_packages(_PROJECT_ROOT / "configs" / "packages.toml")
    assert {p.name for p in packages} == DEFAULT_PACKAGE_NAMES
    assert all(p.schedule_type == "interval" for p in packages)
    navicat = next(p for p in packages if p.name == "navicat")
    assert navicat.parser_config["version"]["kind"] == "xpath"
    assert navicat.parser_config["url"]["x86_64"].endswith(".AppImage")
    by_name: dict[str, PackageConfig] = {p.name: p for p in packages}
    qq_url = by_name["qq"].parser_config["url"]
    assert qq_url["x86_64"]["kind"] == "jmespath"
    assert "x64DownloadUrl.deb ||" in qq_url["x86_64"]["expr"]
    assert by_name["trae"].parser_config == {"region": "cn"}
    assert by_name["trae-sg"].parser_config == {"region": "sg"}
    assert by_name["trae-us"].parser_config == {"region": "va"}
    assert by_name["trae-cn"].parser_config == {"region": "cn"}
    assert by_name["bt-dualboot-ng"].parser_config["version"] == {
        "kind": "jmespath",
        "expr": "info.version",
    }
    # zen 已从专属 parser 迁到 rule：版本是两条规则的链，TOML 里必须写成
    # [[packages.parser_config.version]] 数组，写成单表会让第二条规则挂错
    zen = by_name["zen-browser"]
    assert zen.parser_type == "rule"
    assert isinstance(zen.parser_config["version"], list)
    assert len(zen.parser_config["version"]) == 2
    assert set(zen.parser_config["url"]) == {"x86_64", "aarch64"}
    # orca-ide 的 version/url 子表都必须绑定到它自己，后面新增条目时不能挂错
    orca = by_name["orca-ide"]
    assert orca.parser_type == "rule"
    assert orca.parser_config["version"]["expr"] == "tag_name"
    assert set(orca.parser_config["url"]) == {"x86_64", "aarch64"}
    assert "_amd64.deb" in orca.parser_config["url"]["x86_64"]["expr"]
    assert "_arm64.deb" in orca.parser_config["url"]["aarch64"]["expr"]
    # rustmusic 的 version/url 子表必须绑定到它自己；deb 架构标识是
    # x86_64→amd64、aarch64→arm64，两者不一致，规则写混会取不到 URL
    rust = by_name["rustmusic"]
    assert rust.parser_type == "rule"
    assert rust.archs == ["x86_64", "aarch64"]
    assert set(rust.parser_config["url"]) == {"x86_64", "aarch64"}
    assert "_amd64.deb" in rust.parser_config["url"]["x86_64"]["expr"]
    assert "_arm64.deb" in rust.parser_config["url"]["aarch64"]["expr"]
    # solomd 夹在 orca-ide 与 rustmusic 之间，子表绑定错误会串到相邻包
    solomd = by_name["solomd"]
    assert solomd.parser_type == "rule"
    assert solomd.parser_config["version"]["regex"] == r"^v(\d+\.\d+\.\d+)$"
    assert set(solomd.parser_config["url"]) == {"x86_64", "aarch64"}
    assert "_amd64.deb" in solomd.parser_config["url"]["x86_64"]["expr"]
    assert "_arm64.deb" in solomd.parser_config["url"]["aarch64"]["expr"]


def test_load_rejects_missing_packages_key(tmp_path: Path) -> None:
    """顶层键缺失（拼错/文件被清空）必须报错，而非静默降级为空包列表"""
    path: Path = _write_config(tmp_path, "package = []\n")
    with pytest.raises(ValueError, match="缺少"):
        load_packages(path)


def test_load_allows_explicit_empty_packages(tmp_path: Path) -> None:
    path: Path = _write_config(tmp_path, "packages = []\n")
    assert load_packages(path) == []


def test_load_parses_fields_with_defaults(tmp_path: Path) -> None:
    path: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo"
        parser_type = "rule"
        fetch_url = "https://pypi.org/pypi/demo/json"
        archs = ["any"]
        interval_seconds = 60
        """,
    )
    (pkg,) = load_packages(path)
    assert pkg.parser_type == "rule"
    assert pkg.archs == ["any"]
    assert pkg.parser_config == {}
    assert pkg.enabled is True
    assert pkg.description is None
    assert pkg.schedule_type == "interval"
    assert pkg.interval_seconds == 60
    assert pkg.cron_expr is None
    assert pkg.compute_hashes is False


def test_load_parses_compute_hashes(tmp_path: Path) -> None:
    """compute_hashes 是逐包开关：未声明为 false，声明为 true 时原样保留"""
    path: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "cn-upstream"
        parser_type = "rule"
        fetch_url = "https://example.com/api"
        archs = ["x86_64"]
        interval_seconds = 60
        compute_hashes = true
        """,
    )
    (pkg,) = load_packages(path)
    assert pkg.compute_hashes is True


def test_load_rejects_non_bool_compute_hashes(tmp_path: Path) -> None:
    path: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo"
        parser_type = "rule"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        interval_seconds = 60
        compute_hashes = "yes"
        """,
    )
    with pytest.raises(ValueError, match="compute_hashes 必须为布尔值"):
        load_packages(path)


def test_load_cron_schedule(tmp_path: Path) -> None:
    path: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        cron_expr = "30 3 * * *"
        description = "每日 3:30"
        """,
    )
    (pkg,) = load_packages(path)
    assert pkg.schedule_type == "cron"
    assert pkg.cron_expr == "30 3 * * *"
    assert pkg.description == "每日 3:30"


def test_load_rejects_schedule_missing_and_both(tmp_path: Path) -> None:
    missing: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        """,
    )
    with pytest.raises(ValueError, match="恰好填写一个"):
        load_packages(missing)

    both: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        interval_seconds = 60
        cron_expr = "30 3 * * *"
        """,
    )
    with pytest.raises(ValueError, match="恰好填写一个"):
        load_packages(both)


def test_load_rejects_duplicate_name_and_unknown_key(tmp_path: Path) -> None:
    dup: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        interval_seconds = 60

        [[packages]]
        name = "demo"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        interval_seconds = 60
        """,
    )
    with pytest.raises(ValueError, match="name 重复"):
        load_packages(dup)

    unknown: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        intervel_seconds = 60
        """,
    )
    with pytest.raises(ValueError, match="未知字段"):
        load_packages(unknown)


def test_load_rejects_bad_field_types(tmp_path: Path) -> None:
    bad: Path = _write_config(
        tmp_path,
        """
        [[packages]]
        name = "demo-bad-interval"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        interval_seconds = 0

        [[packages]]
        name = "demo-bad-enabled"
        parser_type = "zen"
        fetch_url = "https://example.com"
        archs = ["x86_64"]
        interval_seconds = 60
        enabled = "yes"
        """,
    )
    # 多条错误一次性报全，而非逐次试错
    with pytest.raises(ValueError) as exc_info:
        load_packages(bad)
    message: str = str(exc_info.value)
    assert "interval_seconds 必须为正整数" in message
    assert "enabled 必须为布尔值" in message
