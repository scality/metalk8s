# coding: utf-8


"""Provides container image retrieval.

The images are downloaded from a repository, by digest, and saved on the disk.

All of these actions are done by a single task.
"""

import hashlib
import json
import operator
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, List, Optional

from doit.tools import config_changed  # type: ignore

from buildchain import constants
from buildchain import oci
from buildchain import types

from . import image


class RemoteImage(image.ContainerImage):
    """A remote container image to download."""

    def __init__(
        self,
        repository: str,
        name: str,
        version: str,
        digest: str,
        destination: Path,
        remote_name: Optional[str] = None,
        **kwargs: Any,
    ):
        """Initialize a remote container image.

        Arguments:
            repository:     repository where the image is stored
            name:           image name
            version:        image version
            digest:         digest of the image upstream, pulled by it
            destination:    save location for the image
            remote_name:    image name in the registry

        Keyword Arguments:
            They are passed to `Target` init method.
        """
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest or ""):
            raise ValueError(
                f"{name}:{version}: pin the digest of the image, as `gcrane digest` "
                f"prints it (got {digest!r})"
            )
        self._repository = repository
        self._digest = digest
        self._remote_name = remote_name or name
        kwargs.setdefault("task_dep", []).append("check_for:skopeo")
        super().__init__(name=name, version=version, destination=destination, **kwargs)

    repository = property(operator.attrgetter("_repository"))
    digest = property(operator.attrgetter("_digest"))
    remote_name = property(operator.attrgetter("_remote_name"))

    @property
    def remote_fullname(self) -> str:
        """Complete image name retrieved from the remote repository."""
        return f"{self.repository}/{self.remote_name}:{self.version}"

    @property
    def remote_fullname_digest(self) -> str:
        """Complete image name retrieved from the remote repository using digest."""
        return f"{self.repository}/{self.remote_name}@{self.digest}"

    def digest_of_tag(self) -> str:
        """Return the digest the tag of the image points to upstream."""
        manifest = _skopeo(
            [*constants.SKOPEO_INSPECT_RAW_ARGS, f"docker://{self.remote_fullname}"]
        )
        return f"sha256:{hashlib.sha256(manifest).hexdigest()}"

    @property
    def layout_dirname(self) -> Path:
        return self.dest_dir.joinpath(self.repository, self.remote_name)

    @property
    def task(self) -> types.TaskDict:
        task = self.basic_task
        task.update(
            {
                "title": lambda _: self.show("PULL IMG"),
                "doc": f"Download {self.name} container image.",
                # The path of an OCI layout does not tell which image it holds.
                "uptodate": [
                    config_changed(
                        {"image": self.remote_fullname, "digest": self.digest}
                    )
                ],
                **self.saved_as([(write_oci_layout, [self], {})]),
            }
        )
        return task


def write_oci_layout(img: RemoteImage) -> None:
    """Write the OCI layout of an image, with its upstream manifests unchanged."""
    source = f"docker://{img.repository}/{img.remote_name}"
    layout = img.layout_dirname

    pinned = _skopeo([*constants.SKOPEO_INSPECT_RAW_ARGS, f"{source}@{img.digest}"])
    oci.write_blob(layout, pinned, img.digest)
    image_digest = img.digest
    if oci.media_type(pinned) in oci.INDEX_MEDIA_TYPES:
        image_digest = oci.platform_image(
            json.loads(pinned), img.remote_fullname_digest
        )

    with tempfile.TemporaryDirectory(dir=layout) as staging:
        _skopeo(
            [
                *constants.SKOPEO_COPY_RAW_ARGS,
                f"{source}@{image_digest}",
                f"dir:{staging}",
            ]
        )
        manifest = Path(staging, "manifest.json").read_bytes()
        oci.write_blob(layout, manifest, image_digest)
        content = json.loads(manifest)
        # A manifest can list a layer twice, skopeo saves it once.
        digests = {
            descriptor["digest"]
            for descriptor in [content["config"], *content["layers"]]
        }
        for digest in digests:
            blob = oci.blob_path(layout, digest)
            Path(staging, blob.name).rename(blob)

    oci.write_index(layout, pinned, img.version)


def _skopeo(command: List[str]) -> bytes:
    result = subprocess.run(command, capture_output=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(
            f"`{' '.join(command)}` failed: {result.stderr.decode().strip()}"
        )
    return result.stdout
