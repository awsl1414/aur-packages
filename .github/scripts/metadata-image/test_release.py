import hashlib
import json
import subprocess
from collections.abc import Mapping
from http.client import IncompleteRead
from pathlib import Path

import pytest
import release

INDEX_MEDIA = "application/vnd.oci.image.index.v1+json"
IMAGE_MEDIA = "application/vnd.oci.image.manifest.v1+json"
REVISION = "a" * 40
GHCR = "ghcr.io/example/aur-metadata"
HUB = "docker.io/example/aur-metadata"
TAG = "v1.0.10"
ABSENT = release.Response(404, None, b'{"errors":[{"code":"MANIFEST_UNKNOWN"}]}')


def test_ref_uses_toml_version(tmp_path: Path) -> None:
    manifest = tmp_path / "pyproject.toml"
    manifest.write_text('[project]\nname = "aur-metadata"\nversion = "1.0.10"\n')
    for ref in ("refs/heads/main", "refs/heads/release/aur-metadata-v1.0.10"):
        assert release.check_ref(ref, manifest) == "1.0.10"
    for ref in ("refs/heads/dev", "refs/tags/v1.0.10", "refs/heads/release/aur-metadata-v1.0.9"):
        with pytest.raises(release.ReleaseError, match="not a release branch"):
            release.check_ref(ref, manifest)


def digest(char: str) -> str:
    return f"sha256:{char * 64}"


def index_response(index: str, *, omit_arm: bool = False) -> release.Response:
    body = json.dumps(
        {
            "schemaVersion": 2,
            "mediaType": INDEX_MEDIA,
            "annotations": {"example.index": index},
            "manifests": [
                {
                    "mediaType": IMAGE_MEDIA,
                    "digest": digest(char),
                    "platform": {"os": os, "architecture": arch},
                }
                for os, arch, char in [
                    ("linux", "amd64", "1"),
                    ("linux", "arm64", "2"),
                    ("unknown", "unknown", "3"),
                ]
                if not (omit_arm and arch == "arm64")
            ],
        }
    ).encode()
    return release.Response(200, "sha256:" + hashlib.sha256(body).hexdigest(), body)


@pytest.mark.parametrize("status", [401, 403, 429, 500, 503])
def test_non_missing_status_fails_closed(status: int) -> None:
    with pytest.raises(release.ReleaseError, match=f"HTTP {status}"):
        release.decode_index(release.Response(status, None, ABSENT.body), GHCR)


@pytest.mark.parametrize(
    "response",
    [
        release.Response(404, None, b'{"errors":[{"code":"NAME_UNKNOWN"}]}'),
        release.Response(404, None, b'{"errors":[]}'),
        release.Response(404, None, b"<html>missing</html>"),
        release.Response(200, digest("1"), index_response("bad digest").body),
        index_response("bad platforms", omit_arm=True),
    ],
)
def test_malformed_or_incomplete_manifest_is_not_missing(response: release.Response) -> None:
    with pytest.raises(release.ReleaseError):
        release.decode_index(response, GHCR)


def test_exact_index_with_attestation_descriptor() -> None:
    response = index_response("candidate")
    assert release.decode_index(response, GHCR) == release.Index(
        str(response.digest), {"linux/amd64": digest("1"), "linux/arm64": digest("2")}
    )
    assert release.decode_index(ABSENT, GHCR) is None


def test_probe_scoped_authentication_and_confirmed_absence() -> None:
    requests: list[tuple[str, Mapping[str, str]]] = []

    def request(url: str, headers: Mapping[str, str]) -> release.Response:
        requests.append((url, headers))
        return release.Response(200, None, b'{"token":"example"}') if len(requests) == 1 else ABSENT

    registry = release.Registry(
        HUB,
        "https://registry.test",
        "example/aur-metadata",
        "https://auth.test/token",
        "registry.test",
        request,
    )
    assert registry.probe(TAG) is None
    assert "scope=repository%3Aexample%2Faur-metadata%3Apull" in requests[0][0]
    assert "service=registry.test" in requests[0][0]
    assert requests[1][0] == f"https://registry.test/v2/example/aur-metadata/manifests/{TAG}"
    assert requests[1][1]["Authorization"] == "Bearer example"
    assert INDEX_MEDIA in requests[1][1]["Accept"]
    with pytest.raises(release.ReleaseError, match="requested index digest"):
        registry = release.Registry(
            GHCR,
            "https://registry.test",
            "example/aur-metadata",
            "https://auth.test/token",
            request=lambda url, _: (
                release.Response(200, None, b'{"token":"example"}')
                if url.startswith("https://auth.test")
                else ABSENT
            ),
        )
        registry.probe(digest("1"))


def test_registry_timeout_does_not_signal_absence() -> None:
    def timeout(_url: str, _headers: Mapping[str, str]) -> release.Response:
        raise TimeoutError

    registry = release.Registry(
        GHCR,
        "https://registry.test",
        "example/aur-metadata",
        "https://auth.test/token",
        request=timeout,
    )
    with pytest.raises(release.ReleaseError, match="TimeoutError"):
        registry.probe(TAG)


def test_truncated_manifest_reports_unknown_in_release_summary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    def request(url: str, _headers: Mapping[str, str]) -> release.Response:
        if "/token?" in url:
            return release.Response(200, None, b'{"token":"test"}')
        if url.startswith("https://ghcr.test/"):
            return ABSENT
        raise IncompleteRead(b'{"errors":', 20)

    registries = tuple(
        release.Registry(
            image,
            f"https://{host}.test",
            "example/aur-metadata",
            f"https://{host}.test/token",
            request=request,
        )
        for image, host in ((GHCR, "ghcr"), (HUB, "hub"))
    )
    summary = tmp_path / "summary.md"
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("RELEASE_VERSION", TAG.removeprefix("v"))
    monkeypatch.setenv("GITHUB_SHA", REVISION)
    monkeypatch.setattr(release, "registries", lambda: registries)
    monkeypatch.setattr("sys.argv", ["release.py", "probe"])

    assert release.main() == 1
    assert "registry lookup failed (IncompleteRead)" in capsys.readouterr().err
    report = summary.read_text(encoding="utf-8")
    assert f"| `{GHCR}` | `缺失` |" in report
    assert f"| `{HUB}` | `未确认` |" in report
    assert not output.exists()


class Repositories:
    def __init__(self) -> None:
        self.responses = {
            name: index_response(name) for name in ("candidate", "conflict", "old", "new")
        }
        self.tags: dict[tuple[str, str], str] = {}
        self.events: list[tuple[str, str]] = []
        self.fail_write: tuple[str, str] | None = None
        self.fail_smoke = False
        self.bad_revision = False
        self.registries = tuple(
            release.Registry(
                image,
                f"https://{host}.test",
                "example/aur-metadata",
                f"https://{host}.test/token",
                request=self.request,
            )
            for image, host in ((GHCR, "ghcr"), (HUB, "hub"))
        )
        self.publisher = release.Publisher(
            self.registries, "1.0.10", REVISION, self.copy, self.smoke, self.version
        )

    def request(self, url: str, _headers: Mapping[str, str]) -> release.Response:
        if "/token?" in url:
            return release.Response(200, None, b'{"token":"test"}')
        image = GHCR if url.startswith("https://ghcr.test") else HUB
        ref = url.rsplit("/", 1)[1]
        name = self.tags.get((image, ref))
        if name is None and ref.startswith("sha256:"):
            return next((value for value in self.responses.values() if value.digest == ref), ABSENT)
        return self.responses[name] if name else ABSENT

    def copy(self, source: str, target: str) -> None:
        image, tag = target.rsplit(":", 1)
        self.events.append(("copy", target))
        if self.fail_write == (image, tag):
            raise release.ReleaseError("interrupted copy")
        name = next(
            name
            for name, response in self.responses.items()
            if response.digest == source.split("@")[1]
        )
        self.tags[image, tag] = name

    def smoke(self, source: str, platform: str, version: str) -> None:
        assert version == "1.0.10"
        assert source.endswith(digest("1" if platform == "linux/amd64" else "2"))
        self.events.append(("smoke", platform))
        if self.fail_smoke and platform == "linux/arm64":
            raise release.ReleaseError("unhealthy arm64")

    def version(
        self, _registry: release.Registry, index: release.Index, revision: str | None
    ) -> tuple[int, ...]:
        if self.bad_revision and revision is not None:
            raise release.ReleaseError("unexpected revision")
        name = next(
            name for name, response in self.responses.items() if response.digest == index.digest
        )
        return {
            "candidate": (1, 0, 10),
            "conflict": (1, 0, 10),
            "old": (1, 0, 9),
            "new": (1, 1, 0),
        }[name]

    def publish(self) -> str:
        existing = self.publisher.existing_source(self.publisher.snapshots(TAG))
        source = self.registries[0] if existing is None else existing[0]
        return self.publisher.publish(source, str(self.responses["candidate"].digest))


@pytest.mark.parametrize("existing", [(), (GHCR,), (HUB,), (GHCR, HUB)])
def test_only_missing_versions_written_after_both_smokes(existing: tuple[str, ...]) -> None:
    repos = Repositories()
    for image in existing:
        repos.tags[image, TAG] = "candidate"
    selected = repos.publisher.existing_source(repos.publisher.snapshots(TAG))
    assert (selected[0].image if selected else None) == (existing[0] if existing else None)
    repos.publish()
    assert repos.events == [
        ("smoke", "linux/amd64"),
        ("smoke", "linux/arm64"),
        *[("copy", f"{image}:{TAG}") for image in (GHCR, HUB) if image not in existing],
        ("copy", f"{GHCR}:latest"),
        ("copy", f"{HUB}:latest"),
    ]


@pytest.mark.parametrize("tag", [TAG, "latest"])
def test_partial_writes_are_resumable(tag: str) -> None:
    repos = Repositories()
    repos.fail_write = (HUB, tag)
    with pytest.raises(release.ReleaseError, match="interrupted copy"):
        repos.publish()
    assert repos.tags[GHCR, tag] == "candidate"
    assert (HUB, tag) not in repos.tags
    assert repos.publisher.observed[HUB, tag] == "写入结果未确认"
    repos.events.clear()
    repos.fail_write = None
    repos.publish()
    assert ("copy", f"{GHCR}:{tag}") not in repos.events
    assert repos.tags[HUB, tag] == "candidate"


def test_conflicting_versions_prevent_writes() -> None:
    repos = Repositories()
    repos.tags[GHCR, TAG] = "candidate"
    repos.tags[HUB, TAG] = "conflict"
    with pytest.raises(release.ReleaseError, match="disagree"):
        repos.publish()
    assert repos.events == []


@pytest.mark.parametrize("failure", ["smoke", "revision"])
def test_failed_candidate_validation_prevents_stable_writes(failure: str) -> None:
    repos = Repositories()
    repos.fail_smoke = failure == "smoke"
    repos.bad_revision = failure == "revision"
    with pytest.raises(release.ReleaseError, match="unhealthy arm64|unexpected revision"):
        repos.publish()
    assert not repos.tags
    assert all(action != "copy" for action, _ in repos.events)


@pytest.mark.parametrize("ahead", [GHCR, HUB])
def test_old_release_does_not_downgrade_either_latest(ahead: str) -> None:
    repos = Repositories()
    for image in (GHCR, HUB):
        repos.tags[image, "latest"] = "new" if image == ahead else "old"
    assert "未改动 latest" in repos.publish()
    assert repos.tags[ahead, "latest"] == "new"
    assert not any(
        action == "copy" and target.endswith(":latest") for action, target in repos.events
    )


def test_latest_conflict_is_detected_before_first_latest_write() -> None:
    repos = Repositories()
    repos.tags[HUB, "latest"] = "conflict"
    with pytest.raises(release.ReleaseError, match="same version at a different digest"):
        repos.publish()
    assert (GHCR, "latest") not in repos.tags


def test_latest_requires_matching_version_tag_read_back() -> None:
    repos = Repositories()

    def copy(source: str, target: str) -> None:
        repos.copy(source, target)
        if target == f"{HUB}:{TAG}":
            repos.tags[HUB, TAG] = "conflict"

    repos.publisher.copy = copy
    with pytest.raises(release.ReleaseError, match="read-back digest differs"):
        repos.publish()
    assert all(tag != "latest" for _, tag in repos.tags)


def test_changes_during_smoke_are_rechecked_before_version_writes() -> None:
    repos = Repositories()

    def smoke(source: str, platform: str, version: str) -> None:
        repos.smoke(source, platform, version)
        repos.tags[HUB, TAG] = "conflict"

    repos.publisher.smoke = smoke
    with pytest.raises(release.ReleaseError, match="existing version changed"):
        repos.publish()
    assert (GHCR, TAG) not in repos.tags


@pytest.mark.parametrize("failure", [None, "version", "start"])
def test_smoke_uses_exact_image_and_cleans_up(
    failure: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, ...]] = []

    def command(*args: str, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        stdout = ""
        match args[1]:
            case "create":
                stdout = "container\n"
            case "start" if failure == "start":
                raise subprocess.CalledProcessError(1, args)
            case "inspect":
                stdout = "running\n"
            case "exec" if args[3] == "sh":
                stdout = "Version: 1.0.9" if failure == "version" else "Version: 1.0.10"
            case "logs":
                stdout = "test container log"
        return subprocess.CompletedProcess(args, 0, stdout, "")

    monkeypatch.setattr(release, "command", command)
    ref = f"{GHCR}@{digest('2')}"
    match failure:
        case "start":
            with pytest.raises(subprocess.CalledProcessError):
                release.smoke_image(ref, "linux/arm64", "1.0.10")
        case "version":
            with pytest.raises(release.ReleaseError, match="unexpected version"):
                release.smoke_image(ref, "linux/arm64", "1.0.10")
        case None:
            release.smoke_image(ref, "linux/arm64", "1.0.10")
    if failure is not None:
        assert ("docker", "logs", "container") in calls
    assert calls[0] == ("docker", "pull", "--platform", "linux/arm64", ref)
    assert calls[1][-1] == ref
    assert calls[-1] == ("docker", "rm", "--force", "--volumes", "container")
