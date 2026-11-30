import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

INDEX_TYPES = {
    "application/vnd.oci.image.index.v1+json",
    "application/vnd.docker.distribution.manifest.list.v2+json",
}
MANIFEST_TYPES = {
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
}
PLATFORMS = ("linux/amd64", "linux/arm64")
VERSION_LABEL = "org.opencontainers.image.version"
REVISION_LABEL = "org.opencontainers.image.revision"
DIGEST = re.compile(r"sha256:[a-f0-9]{64}")
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
REVISION = re.compile(r"[a-f0-9]{40}")


class ReleaseError(RuntimeError):
    pass


def version_number(text: str) -> tuple[int, ...]:
    match = VERSION.fullmatch(text)
    if match is None:
        raise ReleaseError(f"Unsupported stable version: {text!r}")
    return tuple(map(int, match.groups()))


def check_ref(ref: str, manifest: Path) -> str:
    with manifest.open("rb") as file:
        version = tomllib.load(file)["project"]["version"]
    version_number(version)
    if ref not in {"refs/heads/main", f"refs/heads/release/aur-metadata-v{version}"}:
        raise ReleaseError(f"Ref {ref!r} is not a release branch for v{version}")
    return version


@dataclass(frozen=True)
class Index:
    digest: str
    images: Mapping[str, str]


class NoRedirect(HTTPRedirectHandler):
    # Registry endpoints here are fixed; don't forward a Bearer token to a redirect target.
    def redirect_request(
        self, req: Request, fp: object, code: int, msg: str, headers: object, newurl: str
    ) -> None:
        return None


@dataclass(frozen=True)
class Response:
    status: int
    digest: str | None
    body: bytes


def get(url: str, headers: Mapping[str, str]) -> Response:
    try:
        response = build_opener(NoRedirect()).open(Request(url, headers=dict(headers)), timeout=15)
    except HTTPError as error:
        response = error
    with response:
        status = response.status
        if not isinstance(status, int):
            raise ReleaseError("Registry returned no HTTP status")
        return Response(status, response.headers.get("Docker-Content-Digest"), response.read())


def decode_index(response: Response, ref: str) -> Index | None:
    if response.status not in {200, 404}:
        raise ReleaseError(f"{ref}: manifest lookup returned HTTP {response.status}")
    try:
        payload = json.loads(response.body)
    except (ValueError, UnicodeError) as error:
        raise ReleaseError(f"{ref}: invalid manifest response (HTTP {response.status})") from error
    if response.status == 404:
        errors = payload.get("errors") if isinstance(payload, dict) else None
        if (
            isinstance(errors, list)
            and errors
            and all(
                isinstance(item, dict) and item.get("code") == "MANIFEST_UNKNOWN" for item in errors
            )
        ):
            return None
        raise ReleaseError(f"{ref}: HTTP 404 did not confirm a missing manifest")

    digest = "sha256:" + hashlib.sha256(response.body).hexdigest()
    if response.digest != digest:
        raise ReleaseError(f"{ref}: index digest does not match the response body")
    if (
        not isinstance(payload, dict)
        or not isinstance(media_type := payload.get("mediaType"), str)
        or media_type not in INDEX_TYPES
        or payload.get("schemaVersion") != 2
        or not isinstance(payload.get("manifests"), list)
    ):
        raise ReleaseError(f"{ref}: expected a multi-platform image index")

    images: dict[str, str] = {}
    for descriptor in payload["manifests"]:
        if not isinstance(descriptor, dict):
            raise ReleaseError(f"{ref}: invalid index descriptor")
        platform = descriptor.get("platform")
        if not isinstance(platform, dict):
            continue
        name = f"{platform.get('os')}/{platform.get('architecture')}"
        if name not in PLATFORMS:
            continue
        child = descriptor.get("digest")
        media_type = descriptor.get("mediaType")
        if (
            name in images
            or not isinstance(child, str)
            or DIGEST.fullmatch(child) is None
            or not isinstance(media_type, str)
            or media_type not in MANIFEST_TYPES
        ):
            raise ReleaseError(f"{ref}: invalid or ambiguous descriptor for {name}")
        images[name] = child
    if images.keys() != set(PLATFORMS) or len(set(images.values())) != len(PLATFORMS):
        raise ReleaseError(f"{ref}: expected distinct amd64 and arm64 images")
    return Index(digest, images)


@dataclass(frozen=True)
class Registry:
    image: str
    api: str
    repository: str
    token_url: str
    service: str | None = None
    request: Callable[[str, Mapping[str, str]], Response] = get

    def probe(self, reference: str) -> Index | None:
        ref = f"{self.image} ({reference})"
        params = {"scope": f"repository:{self.repository}:pull"}
        if self.service is not None:
            params["service"] = self.service
        try:
            auth = self.request(f"{self.token_url}?{urlencode(params)}", {})
            if auth.status != 200:
                raise ReleaseError(f"{ref}: token request returned HTTP {auth.status}")
            payload = json.loads(auth.body)
            token = payload.get("token") if isinstance(payload, dict) else None
            if (
                not isinstance(token, str)
                or not token
                or not token.isascii()
                or not token.isprintable()
            ):
                raise ReleaseError(f"{ref}: registry did not provide a pull token")
            response = self.request(
                f"{self.api}/v2/{self.repository}/manifests/{reference}",
                {
                    "Accept": ", ".join(sorted(INDEX_TYPES | MANIFEST_TYPES)),
                    "Authorization": f"Bearer {token}",
                },
            )
        except (HTTPException, OSError, ValueError) as error:
            raise ReleaseError(f"{ref}: registry lookup failed ({type(error).__name__})") from error
        result = decode_index(response, ref)
        if DIGEST.fullmatch(reference) and (result is None or result.digest != reference):
            raise ReleaseError(f"{ref}: requested index digest is not available")
        return result


def registries() -> tuple[Registry, ...]:
    ghcr_image = os.environ["GHCR_IMAGE"].lower()
    hub_repo = f"{os.environ['DOCKERHUB_OWNER']}/aur-metadata"
    return (
        Registry(
            ghcr_image,
            "https://ghcr.io",
            ghcr_image.removeprefix("ghcr.io/"),
            "https://ghcr.io/token",
        ),
        Registry(
            f"docker.io/{hub_repo}",
            "https://registry-1.docker.io",
            hub_repo,
            "https://auth.docker.io/token",
            "registry.docker.io",
        ),
    )


def command(*args: str, timeout: int = 60, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=check)


def copy_image(source: str, target: str) -> None:
    command("regctl", "image", "copy", source, target, timeout=600)


def image_labels(image: str, platform: str, digest: str) -> dict[str, str]:
    config = json.loads(
        command("regctl", "image", "inspect", "--format", "raw-body", f"{image}@{digest}").stdout
    )
    if f"{config.get('os')}/{config.get('architecture')}" != platform:
        raise ReleaseError(f"{image}@{digest}: image config does not match {platform}")
    labels = config.get("config", {}).get("Labels")
    if not isinstance(labels, dict) or not all(isinstance(value, str) for value in labels.values()):
        raise ReleaseError(f"{image}@{digest}: invalid OCI release labels")
    return labels


def index_version(registry: Registry, index: Index, revision: str | None = None) -> tuple[int, ...]:
    versions = set()
    for platform, digest in index.images.items():
        labels = image_labels(registry.image, platform, digest)
        versions.add(version_number(labels.get(VERSION_LABEL, "").removeprefix("v")))
        if revision is not None and labels.get(REVISION_LABEL) != revision:
            raise ReleaseError(f"{registry.image}@{digest}: revision does not match {revision}")
    if len(versions) != 1:
        raise ReleaseError(f"{registry.image}@{index.digest}: platform versions disagree")
    return versions.pop()


def smoke_image(image: str, platform: str, version: str) -> None:
    command("docker", "pull", "--platform", platform, image, timeout=300)
    container = command(
        "docker",
        "create",
        "--network",
        "none",
        "--pull=never",
        "--platform",
        platform,
        image,
    ).stdout.strip()
    try:
        command("docker", "start", container, timeout=30)
        deadline = time.monotonic() + 75
        while time.monotonic() < deadline:
            state = command(
                "docker", "inspect", "--format", "{{.State.Status}}", container, timeout=5
            )
            if state.stdout.strip() != "running":
                raise ReleaseError(f"{platform}: container is not running")
            # 主动调用镜像的健康探针，不必等待 Docker 的首个健康检查周期。
            probe = command(
                "docker",
                "exec",
                container,
                "aur-metadata",
                "--config",
                "/app/configs/config.docker.toml",
                "healthcheck",
                timeout=10,
                check=False,
            )
            if probe.returncode == 0:
                installed = command(
                    "docker",
                    "exec",
                    container,
                    "sh",
                    "-ec",
                    "grep -h '^Version: ' /app/.venv/lib/python*/site-packages/aur_metadata-*.dist-info/METADATA",
                    timeout=10,
                ).stdout.strip()
                if installed != f"Version: {version}":
                    raise ReleaseError(
                        f"{platform}: installed distribution has an unexpected version: {installed!r}"
                    )
                return
            time.sleep(1)
        raise ReleaseError(f"{platform}: container did not pass healthcheck")
    except Exception:
        logs = command("docker", "logs", container, timeout=10, check=False)
        print(logs.stdout, logs.stderr, file=sys.stderr)
        raise
    finally:
        command("docker", "rm", "--force", "--volumes", container, timeout=30)


def digest_of(index: Index | None) -> str | None:
    return None if index is None else index.digest


@dataclass
class Publisher:
    registries: tuple[Registry, ...]
    version: str
    revision: str
    copy: Callable[[str, str], None] = copy_image
    smoke: Callable[[str, str, str], None] = smoke_image
    read_version: Callable[[Registry, Index, str | None], tuple[int, ...]] = index_version
    observed: dict[tuple[str, str], str] = field(default_factory=dict, init=False)

    @property
    def tag(self) -> str:
        return f"v{self.version}"

    def observe(self, registry: Registry, tag: str) -> Index | None:
        key = (registry.image, tag)
        self.observed[key] = "未确认"
        index = registry.probe(tag)
        self.observed[key] = digest_of(index) or "缺失"
        print(f"{registry.image}:{tag}: {self.observed[key]}")
        return index

    def snapshots(self, tag: str) -> list[Index | None]:
        return [self.observe(registry, tag) for registry in self.registries]

    def existing_source(self, versions: list[Index | None]) -> tuple[Registry, Index] | None:
        found = [
            (registry, index)
            for registry, index in zip(self.registries, versions, strict=True)
            if index
        ]
        if len({index.digest for _, index in found}) > 1:
            raise ReleaseError(f"{self.tag}: registries disagree on the existing index digest")
        return found[0] if found else None

    def copy_and_verify(self, source: str, registry: Registry, tag: str, digest: str) -> None:
        # 复制失败不代表服务端没写入；只把读回的摘要记为已确认。
        self.observed[registry.image, tag] = "写入结果未确认"
        self.copy(source, f"{registry.image}:{tag}")
        if digest_of(self.observe(registry, tag)) != digest:
            raise ReleaseError(f"{registry.image}:{tag}: read-back digest differs from {digest}")

    def publish(self, source: Registry, digest: str) -> str:
        versions = self.snapshots(self.tag)
        existing = self.existing_source(versions)
        if existing is not None and existing[1].digest != digest:
            raise ReleaseError(f"{self.tag}: existing version does not match candidate {digest}")
        candidate = source.probe(digest)
        if candidate is None or candidate.digest != digest:
            raise ReleaseError(f"Candidate {source.image}@{digest} is unavailable")
        target_version = version_number(self.version)
        if self.read_version(source, candidate, self.revision) != target_version:
            raise ReleaseError(f"Candidate {digest} does not match {self.tag}")
        for platform in PLATFORMS:
            print(f"Smoke-test {platform} from {digest}", flush=True)
            self.smoke(f"{source.image}@{candidate.images[platform]}", platform, self.version)

        # 拉取和启动两个架构之间可能经过数分钟，写任何版本标签前重新核对两侧。
        versions = self.snapshots(self.tag)
        existing = self.existing_source(versions)
        if existing is not None and existing[1].digest != digest:
            raise ReleaseError(f"{self.tag}: existing version changed during smoke tests")
        source_ref = f"{source.image}@{digest}"
        for registry in self.registries:
            current = self.observe(registry, self.tag)
            if current is None:
                self.copy_and_verify(source_ref, registry, self.tag, digest)
            elif current.digest != digest:
                raise ReleaseError(
                    f"{registry.image}:{self.tag}: refusing to overwrite {current.digest}"
                )
        if any(digest_of(index) != digest for index in self.snapshots(self.tag)):
            raise ReleaseError(f"{self.tag}: version tags do not both match {digest}")

        latest = self.snapshots("latest")
        newer = False
        for registry, index in zip(self.registries, latest, strict=True):
            if index is None or index.digest == digest:
                continue
            current_version = self.read_version(registry, index, None)
            if current_version == target_version:
                raise ReleaseError(
                    f"{registry.image}:latest has the same version at a different digest"
                )
            newer |= current_version > target_version
        if newer:
            return "版本标签已确认；至少一侧已有更高版本，未改动 latest"

        expected = [digest_of(index) for index in latest]
        for i, registry in enumerate(self.registries):
            if expected[i] == digest:
                continue
            if list(map(digest_of, self.snapshots("latest"))) != expected:
                raise ReleaseError(
                    "A latest tag changed during promotion; refusing to overwrite it"
                )
            self.copy_and_verify(source_ref, registry, "latest", digest)
            expected[i] = digest
        if any(digest_of(index) != digest for index in self.snapshots("latest")):
            raise ReleaseError(f"latest: tags do not both match {digest}")
        return "两侧版本标签与 latest 均已确认"

    def summary(self, digest: str, outcome: str) -> None:
        lines = [
            f"### aur-metadata {self.tag}",
            "",
            f"- 源码提交：`{self.revision}`",
            f"- 镜像索引：`{digest or '未确定'}`",
            f"- 结果：{outcome}",
            "",
            "| 镜像仓库 | 版本标签 | latest |",
            "| --- | --- | --- |",
        ]
        for registry in self.registries:
            version = self.observed.get((registry.image, self.tag), "未核对")
            latest = self.observed.get((registry.image, "latest"), "未核对")
            lines.append(f"| `{registry.image}` | `{version}` | `{latest}` |")
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with Path(summary).open("a", encoding="utf-8") as file:
                file.write("\n".join(lines) + "\n")
        print(outcome)


def output(**values: str) -> None:
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as file:
        file.writelines(f"{key}={value}\n" for key, value in values.items())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("check-ref", "probe", "publish"))
    operation = parser.parse_args().operation
    try:
        if operation == "check-ref":
            output(
                version=check_ref(
                    os.environ["GITHUB_REF"], Path("projects/aur-metadata/pyproject.toml")
                )
            )
            return 0
        version = os.environ["RELEASE_VERSION"]
        revision = os.environ["GITHUB_SHA"]
        version_number(version)
        if REVISION.fullmatch(revision) is None:
            raise ReleaseError("Invalid source revision")
        publisher = Publisher(registries(), version, revision)
        if operation == "probe":
            try:
                source = publisher.existing_source(publisher.snapshots(publisher.tag))
            except ReleaseError:
                publisher.summary("", "两侧版本标签未能完成核对，未开始发布")
                raise
            if source is not None:
                output(image=source[0].image, digest=source[1].digest)
            publisher.summary(
                source[1].digest if source else "",
                "版本标签预检完成；下方发布结果确认正式标签是否写入",
            )
            return 0
        digest = os.environ["SOURCE_DIGEST"]
        name = os.environ["SOURCE_IMAGE"].lower()
        source_registry = next(
            (registry for registry in publisher.registries if registry.image == name), None
        )
        outcome = "发布未完成，请按同一源码提交重跑"
        try:
            if source_registry is None or DIGEST.fullmatch(digest) is None:
                raise ReleaseError("Missing or invalid candidate registry or digest")
            outcome = publisher.publish(source_registry, digest)
        finally:
            publisher.summary(digest if DIGEST.fullmatch(digest) else "", outcome)
    except subprocess.CalledProcessError as error:
        print(
            f"{error.cmd[0]} exited with code {error.returncode}: {error.stderr}", file=sys.stderr
        )
        return 1
    except (ReleaseError, OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
