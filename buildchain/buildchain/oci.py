# coding: utf-8

"""Read and write container images as OCI layouts and Docker archives.

An image is saved on the ISO as an OCI layout, which the cluster registry
serves. The nodes import some of them before that registry runs, from a Docker
archive written out of the layout.
"""

import hashlib
import io
import json
import tarfile
from pathlib import Path
from typing import Any, Dict

from buildchain import constants

INDEX_MEDIA_TYPES = frozenset(
    {
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
    }
)

GZIP_MAGIC = b"\x1f\x8b"

_CHUNK_SIZE = 1024 * 1024


def blob_path(layout: Path, digest: str) -> Path:
    """Return the path of a blob in a layout."""
    algorithm, _, encoded = digest.partition(":")
    if algorithm != "sha256":
        raise ValueError(f"unsupported digest algorithm: {digest}")
    return layout / "blobs" / "sha256" / encoded


def write_blob(layout: Path, content: bytes, digest: str) -> None:
    """Write a blob in a layout, checking its digest."""
    actual = f"sha256:{hashlib.sha256(content).hexdigest()}"
    if actual != digest:
        raise ValueError(f"expected a blob of digest {digest}, got {actual}")
    path = blob_path(layout, digest)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def move_blob(layout: Path, source: Path, digest: str) -> None:
    """Move a file into a layout, as the blob of the given digest."""
    path = blob_path(layout, digest)
    path.parent.mkdir(parents=True, exist_ok=True)
    source.rename(path)
    # The ISO keeps the mode, and the registry does not run as root.
    path.chmod(0o644)


def write_index(layout: Path, manifest: bytes, version: str) -> None:
    """Make a layout point to a manifest it holds, as its only image."""
    (layout / "oci-layout").write_text(json.dumps({"imageLayoutVersion": "1.0.0"}))
    index = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.index.v1+json",
        "manifests": [
            {
                "mediaType": media_type(manifest),
                "digest": f"sha256:{hashlib.sha256(manifest).hexdigest()}",
                "size": len(manifest),
                "annotations": {"org.opencontainers.image.ref.name": version},
            }
        ],
    }
    (layout / "index.json").write_text(json.dumps(index))


def media_type(manifest: bytes) -> str:
    """Return the media type of a manifest, which may not declare it."""
    content = json.loads(manifest)
    if "mediaType" in content:
        return str(content["mediaType"])
    if "manifests" in content:
        return "application/vnd.oci.image.index.v1+json"
    return "application/vnd.oci.image.manifest.v1+json"


def platform_image(index: Dict[str, Any], name: str) -> str:
    """Return the digest of the image for `constants.IMAGE_PLATFORM`."""
    wanted = constants.IMAGE_PLATFORM
    for descriptor in index["manifests"]:
        platform = descriptor.get("platform", {})
        if all(platform.get(key) == value for key, value in wanted.items()):
            if descriptor.get("mediaType") in INDEX_MEDIA_TYPES:
                break
            return str(descriptor["digest"])
    raise ValueError(f"{name} has no {'/'.join(wanted.values())} image manifest")


def write_docker_archive(layout: Path, reference: str, destination: Path) -> None:
    """Write the image of a layout as a Docker archive, named `reference`.

    The layers stay compressed: containerd and `imagecachectl` read them so,
    and a boot cache then takes no more room as an archive than as a layout.
    """
    manifest = _image_manifest(layout, reference.rpartition(":")[2])
    config = manifest["config"]["digest"]
    layers = [layer["digest"] for layer in manifest["layers"]]

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(destination, "w") as archive:
        config_name = f"{blob_path(layout, config).name}.json"
        _add_blob(archive, layout, config, config_name)
        # A manifest can list a layer twice.
        for digest in dict.fromkeys(layers):
            with blob_path(layout, digest).open("rb") as layer:
                if layer.read(len(GZIP_MAGIC)) != GZIP_MAGIC:
                    raise ValueError(f"{digest} of {layout} is not a gzip layer")
            _add_blob(archive, layout, digest, _layer_name(layout, digest))
        content = json.dumps(
            [
                {
                    "Config": config_name,
                    "RepoTags": [reference],
                    "Layers": [_layer_name(layout, digest) for digest in layers],
                }
            ]
        ).encode()
        entry = tarfile.TarInfo("manifest.json")
        entry.size = len(content)
        archive.addfile(entry, io.BytesIO(content))


def _image_manifest(layout: Path, version: str) -> Dict[str, Any]:
    """Return the manifest of the image a layout holds for our platform."""
    (descriptor,) = json.loads((layout / "index.json").read_text())["manifests"]
    held = descriptor["annotations"]["org.opencontainers.image.ref.name"]
    if held != version:
        raise ValueError(f"{layout} holds {held}, not {version}")
    manifest: Dict[str, Any] = json.loads(
        blob_path(layout, descriptor["digest"]).read_bytes()
    )
    if descriptor["mediaType"] in INDEX_MEDIA_TYPES:
        digest = platform_image(manifest, str(layout))
        manifest = json.loads(blob_path(layout, digest).read_bytes())
    return manifest


def _layer_name(layout: Path, digest: str) -> str:
    return f"{blob_path(layout, digest).name}.tar.gz"


def _add_blob(archive: tarfile.TarFile, layout: Path, digest: str, name: str) -> None:
    """Add a blob to an archive, checking its digest."""
    path = blob_path(layout, digest)
    checksum = hashlib.sha256()
    with path.open("rb") as blob:
        while chunk := blob.read(_CHUNK_SIZE):
            checksum.update(chunk)
        if f"sha256:{checksum.hexdigest()}" != digest:
            raise ValueError(f"{path} does not match its digest")
        blob.seek(0)
        entry = tarfile.TarInfo(name)
        entry.size = path.stat().st_size
        archive.addfile(entry, blob)
