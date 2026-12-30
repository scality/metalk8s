# coding: utf-8

"""Unit tests for `buildchain.oci`."""

import gzip
import hashlib
import json
import tarfile
from pathlib import Path
from typing import Any, Dict, List

import pytest

from buildchain import oci

REFERENCE = "registry.invalid/project/some-image:1.0.0"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
INDEX = "application/vnd.oci.image.index.v1+json"


def digest_of(content: bytes) -> str:
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


def blob(layout: Path, digest: str) -> Path:
    return layout / "blobs" / "sha256" / digest.removeprefix("sha256:")


class Image:
    """An image, and the blobs of its layout."""

    def __init__(self, layers: List[bytes], architecture: str = "amd64") -> None:
        self.layers = [gzip.compress(layer, mtime=0) for layer in layers]
        self.config = json.dumps(
            {
                "architecture": architecture,
                "rootfs": {"diff_ids": [digest_of(layer) for layer in layers]},
            }
        ).encode()
        self.manifest = json.dumps(
            {
                "schemaVersion": 2,
                "mediaType": MANIFEST,
                "config": {"digest": digest_of(self.config)},
                "layers": [{"digest": digest_of(layer)} for layer in self.layers],
            }
        ).encode()

    def write(self, layout: Path, version: str = "1.0.0") -> None:
        for content in (self.config, self.manifest, *self.layers):
            oci.write_blob(layout, content, digest_of(content))
        oci.write_index(layout, self.manifest, version)


@pytest.fixture(name="layout")
def fixture_layout(tmp_path: Path) -> Path:
    return tmp_path / "layout"


def read_archive(path: Path) -> Dict[str, Any]:
    """Read an archive the way an importer does, through its `manifest.json`."""
    with tarfile.open(path) as archive:

        def read(name: str) -> bytes:
            member = archive.extractfile(name)
            assert member is not None
            return member.read()

        (entry,) = json.loads(read("manifest.json"))
        return {
            "names": archive.getnames(),
            "tags": entry["RepoTags"],
            "config": read(entry["Config"]),
            "layers": [read(layer) for layer in entry["Layers"]],
        }


class TestMoveBlob:
    def test_everyone_can_read_it(self, tmp_path: Path, layout: Path) -> None:
        # The ISO keeps the mode, and the registry does not run as root.
        source = tmp_path / "blob"
        source.write_bytes(b"layer")
        source.chmod(0o600)
        digest = digest_of(b"layer")
        oci.move_blob(layout, source, digest)
        assert blob(layout, digest).read_bytes() == b"layer"
        assert blob(layout, digest).stat().st_mode & 0o777 == 0o644
        assert not source.exists()


class TestDockerArchive:
    def test_holds_the_image_unchanged(self, tmp_path: Path, layout: Path) -> None:
        image = Image([b"first", b"second"])
        image.write(layout)
        oci.write_docker_archive(layout, REFERENCE, tmp_path / "image.tar")
        archive = read_archive(tmp_path / "image.tar")
        assert archive["tags"] == [REFERENCE]
        assert archive["config"] == image.config
        assert archive["layers"] == image.layers

    def test_picks_the_amd64_image_of_an_index(
        self, tmp_path: Path, layout: Path
    ) -> None:
        image = Image([b"amd64 layer"])
        image.write(layout)
        others = Image([b"arm64 layer"], architecture="arm64")
        index = json.dumps(
            {
                "schemaVersion": 2,
                "mediaType": INDEX,
                "manifests": [
                    {
                        "digest": digest_of(manifest),
                        "platform": {"os": "linux", "architecture": architecture},
                    }
                    for architecture, manifest in (
                        ("arm64", others.manifest),
                        ("amd64", image.manifest),
                    )
                ],
            }
        ).encode()
        oci.write_blob(layout, index, digest_of(index))
        oci.write_index(layout, index, "1.0.0")
        oci.write_docker_archive(layout, REFERENCE, tmp_path / "image.tar")
        assert read_archive(tmp_path / "image.tar")["config"] == image.config

    def test_a_layer_listed_twice_is_stored_once(
        self, tmp_path: Path, layout: Path
    ) -> None:
        image = Image([b"same", b"same"])
        image.write(layout)
        oci.write_docker_archive(layout, REFERENCE, tmp_path / "image.tar")
        archive = read_archive(tmp_path / "image.tar")
        assert archive["layers"] == image.layers
        assert len(archive["names"]) == len(set(archive["names"])) == 3

    def test_replaces_an_existing_archive(self, tmp_path: Path, layout: Path) -> None:
        Image([b"layer"]).write(layout)
        (tmp_path / "image.tar").write_bytes(b"stale")
        oci.write_docker_archive(layout, REFERENCE, tmp_path / "image.tar")
        assert read_archive(tmp_path / "image.tar")["tags"] == [REFERENCE]

    def test_another_version_in_the_layout_is_an_error(
        self, tmp_path: Path, layout: Path
    ) -> None:
        # The path of a layout has no version: it could hold a stale image.
        Image([b"layer"]).write(layout, version="0.9.0")
        with pytest.raises(ValueError, match="holds 0.9.0, not 1.0.0"):
            oci.write_docker_archive(layout, REFERENCE, tmp_path / "image.tar")

    def test_a_corrupted_layer_is_an_error(self, tmp_path: Path, layout: Path) -> None:
        image = Image([b"layer"])
        image.write(layout)
        blob(layout, digest_of(image.layers[0])).write_bytes(b"\x1f\x8bcorrupted")
        with pytest.raises(ValueError, match="does not match its digest"):
            oci.write_docker_archive(layout, REFERENCE, tmp_path / "image.tar")

    def test_a_layer_not_gzipped_is_an_error(
        self, tmp_path: Path, layout: Path
    ) -> None:
        image = Image([b"layer"])
        image.layers = [b"\x28\xb5\x2f\xfd zstd"]
        manifest = json.loads(image.manifest)
        manifest["layers"] = [{"digest": digest_of(image.layers[0])}]
        image.manifest = json.dumps(manifest).encode()
        image.write(layout)
        with pytest.raises(ValueError, match="not a gzip layer"):
            oci.write_docker_archive(layout, REFERENCE, tmp_path / "image.tar")
