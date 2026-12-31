# coding: utf-8

"""Tasks to put container images on the ISO.

This module provides two services:
- building an image from a local Dockerfile
- downloading a prebuilt image from a registry

In either cases, those images are saved in a specific directory under the
ISO's root.

Overview:

                                  ┌───────────┐
                            ╱────>│pull:image1│───────     ┌─────────┐
                 ┌────────┐╱      └───────────┘       ╲    │         │
                 │        │       ┌───────────┐        ╲   │  dedup  │
             ───>│  pull  │──────>│pull:image2│───────────>│  layers │
            ╱    │        │       └───────────┘        ╱   │         │
┌─────────┐╱     └────────┘╲      ┌───────────┐       ╱    └─────────┘
│         │                 ╲────>│pull:image3│───────      ╱
│  mkdir  │                       └───────────┘            ╱
│         │                                               ╱
└─────────┘╲     ┌────────┐                              ╱
            ╲    │        │       ┌────────────┐        ╱
             ───>│  build │──────>│build:image3│───────╱
                 │        │       └────────────┘
                 └────────┘
"""

import datetime
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple, Union

from buildchain import builder
from buildchain import config
from buildchain import constants
from buildchain import coreutils
from buildchain import docker_command
from buildchain import oci
from buildchain import targets
from buildchain import types
from buildchain import utils
from buildchain import versions


def task_images() -> types.TaskDict:
    """Pull/Build the container images."""
    return {
        "actions": None,
        "task_dep": [
            "_image_mkdir_root",
            "_image_pull",
            "_image_boot_cache_context",
            "_image_build",
            "_image_dedup_layers",
        ],
    }


def task__image_mkdir_root() -> types.TaskDict:
    """Create the images root directory."""
    return targets.Mkdir(
        directory=constants.ISO_IMAGE_ROOT, task_dep=["_iso_mkdir_root"]
    ).task


def task__image_builder() -> types.TaskDict:
    """Create the BuildKit builder of the images we ship."""
    return {
        "title": lambda _: f"{'IMG BUILDER': <{constants.CMD_WIDTH}} "
        f"{constants.BUILDX_BUILDER}",
        "actions": [docker_command.create_builder],
        "task_dep": ["check_for:docker"],
        "uptodate": [False],
    }


def task__image_pull() -> Iterator[types.TaskDict]:
    """Download the container images."""
    for image in TO_PULL.values():
        yield image.task


def task__image_build() -> Iterator[types.TaskDict]:
    """Build the container images."""
    for image in TO_BUILD:
        yield image.task


def task__image_boot_cache_mkdir_root() -> types.TaskDict:
    """Create the root of the boot cache build contexts.

    Owning the directory here is what lets `doit clean` remove it: the
    per-variant tasks only clean the directory of their own variant, and a
    leftover empty root keeps the build root from being removed.
    """
    return targets.Mkdir(
        directory=constants.BOOT_CACHE_ROOT, task_dep=["_build_root"]
    ).task


def task__image_boot_cache_context() -> Iterator[types.TaskDict]:
    """Assemble the build context of each boot cache image."""
    for variant in BOOT_CACHE_VARIANTS:
        yield _boot_cache_context_task(variant)


def task__image_calc_build_deps() -> Iterator[types.TaskDict]:
    """Compute dependencies from the Dockerfile of locally built images."""
    for image in TO_BUILD:
        yield image.calc_deps_task
    for builder_image in builder.BUILDERS:
        yield builder_image.calc_deps_task


def task__image_dedup_layers() -> types.TaskDict:
    """De-duplicate the images' layers with hard links."""

    def show() -> str:
        return (
            f"{'HARDLINK': <{constants.CMD_WIDTH}} "
            f"{utils.build_relpath(constants.ISO_IMAGE_ROOT)}"
        )

    task = targets.Target(
        task_dep=["check_for:hardlink", "_image_pull", "_image_build"]
    ).basic_task
    task["title"] = lambda _: show()
    task["actions"] = [
        [config.ExtCommand.HARDLINK.value, "-c", constants.ISO_IMAGE_ROOT]
    ]
    return task


def task_check_image_pins() -> types.TaskDict:
    """Check that the pinned image digests match their tags upstream.

    With `--base <revision>`, only the images whose pin changed since that git
    revision are checked: a tag re-pushed upstream must not fail the check of
    an unrelated change, since the build pulls the pinned digest anyway.
    """
    return {
        "title": lambda _: f"{'CHECK PINS': <{constants.CMD_WIDTH}} images",
        "actions": [_check_image_pins],
        "params": [
            {
                "name": "base",
                "long": "base",
                "type": str,
                "default": "",
                "help": "only check the images whose pin changed since this revision",
            }
        ],
        "task_dep": ["check_for:git", "check_for:crane"],
        "uptodate": [False],
        "verbosity": 2,
    }


# Helpers {{{
def _check_image_pins(base: str) -> bool:
    """Check that the tag of each image points to its pinned digest upstream."""
    to_check = list(TO_PULL.values())
    if base:
        previous = _image_pins_at(base)
        to_check = [
            img
            for img in to_check
            if previous.get(img.name) != (img.version, img.digest)
        ]
        if not to_check:
            print(f"No image pin changed since {base}.")
    mismatches = 0
    for img in to_check:
        upstream = img.digest_of_tag()
        if upstream == img.digest:
            print(f"OK        {img.remote_fullname}")
        else:
            mismatches += 1
            print(
                f"MISMATCH  {img.remote_fullname} points to {upstream}, "
                f"but {img.digest} is pinned"
            )
    return mismatches == 0


def _image_pins_at(revision: str) -> Dict[str, Tuple[str, Optional[str]]]:
    """Return the version and digest of each image at a git revision.

    `versions.py` is kept valid in a standalone context, so its copy at that
    revision runs as is.
    """
    path = Path(versions.__file__).resolve().relative_to(constants.ROOT)
    result = subprocess.run(
        [config.ExtCommand.GIT.value, "show", f"{revision}:{path}"],
        capture_output=True,
        check=False,
        cwd=constants.ROOT,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"cannot read {path} at {revision}: {result.stderr}")
    namespace: Dict[str, Any] = {
        "__name__": "versions_at_revision",
        "__file__": versions.__file__,
    }
    # pylint: disable-next=exec-used
    exec(compile(result.stdout, f"{revision}:{path}", "exec"), namespace)
    return {
        image.name: (image.version, image.digest)
        for image in namespace["CONTAINER_IMAGES"]
    }


def _get_image_info(name: str) -> versions.Image:
    """Retrieve an `Image` information by name from the versions listing."""
    try:
        return versions.CONTAINER_IMAGES_MAP[name]
    except KeyError as exc:
        raise ValueError(f'Missing version for container image "{name}"') from exc


def _remote_image(name: str, repository: str, **overrides: Any) -> targets.RemoteImage:
    """Build a `RemoteImage` from a name and a repository.

    Provides sane defaults, relies on `versions.REMOTE_NAMES` and
    `ARCHIVED_IMAGES` to add some arguments.
    """
    overrides.setdefault("destination", constants.ISO_IMAGE_ROOT)
    overrides.setdefault("task_dep", []).append("_image_mkdir_root")

    image_info = _get_image_info(name)
    kwargs = dict(
        image_info._asdict(),
        repository=repository,
        **overrides,
    )

    if name in ARCHIVED_IMAGES:
        kwargs["archive_reference"] = _node_image_fullname(name, image_info.version)

    if name in versions.REMOTE_NAMES:
        kwargs["remote_name"] = versions.REMOTE_NAMES[name]

    return targets.RemoteImage(**kwargs)


def _node_image_fullname(name: str, version: str) -> str:
    """Return the name under which an image is known on a node.

    A cached archive is imported as-is (no re-tagging), so it must already
    carry the name the kubelet asks for: the full upstream name, which the
    cluster registry serves from the ISO.
    """
    return f"{versions.image_fullname(name)}:{version}"


def _boot_cache_context(variant: str) -> Path:
    """Return the build context directory of a boot cache variant."""
    return constants.BOOT_CACHE_ROOT / variant


def _boot_cache_context_task(variant: str) -> types.TaskDict:
    """Fill the build context of a boot cache variant with its archives.

    The archives are written from the OCI layouts already on the ISO, so no
    image is downloaded or built twice, and they stay under the build root:
    only the boot cache images themselves are shipped.
    """
    try:
        members = [CACHEABLE_IMAGES[name] for name in BOOT_CACHE_VARIANTS[variant]]
    except KeyError as exc:
        raise ValueError(
            f'Boot cache variant "{variant}" lists {exc} which is not an image '
            "saved on the ISO: pull or build it, or fix `BOOT_CACHE_VARIANTS`"
        ) from exc
    images_dir = _boot_cache_context(variant) / "images"
    archives = [images_dir / f"{img.name}-{img.version}.tar" for img in members]

    def prepare() -> None:
        # Start from an empty directory: the whole of it ends up in the boot
        # cache image, so an archive left over from a previous version bump
        # would be shipped.
        coreutils.rm_rf(images_dir)
        images_dir.mkdir(parents=True)

    actions: List[types.Action] = [prepare]
    for image, archive in zip(members, archives, strict=True):
        reference = _node_image_fullname(image.name, image.version)
        actions.append(
            (oci.write_docker_archive, [image.layout_dirname, reference, archive], {})
        )

    task = targets.Target(
        targets=archives,
        file_dep=[image.layout_dirname / "index.json" for image in members],
        task_dep=["_image_boot_cache_mkdir_root"],
        task_name=variant,
    ).basic_task
    task["title"] = lambda _: f"{'BOOT CACHE': <{constants.CMD_WIDTH}} {variant}"
    task["doc"] = f"Assemble the {variant} boot cache build context."
    task["actions"] = actions
    task["clean"] = [(coreutils.rm_rf, [_boot_cache_context(variant)], {})]
    return task


def _boot_cache_image(variant: str) -> targets.LocalImage:
    """Build a boot cache image from the context assembled for its variant."""
    name = f"metalk8s-boot-cache-{variant}"
    return _local_image(
        name=name,
        dockerfile=constants.ROOT / "images" / "metalk8s-boot-cache" / "Dockerfile",
        build_context=_boot_cache_context(variant),
        # Nodes import the image from this archive before any registry is
        # reachable, and pull it from the registry afterwards: it is shipped
        # both ways, like `pause` and `nginx`.
        archive_reference=_node_image_fullname(name, versions.VERSION),
        task_dep=[f"_image_boot_cache_context:{variant}"],
    )


def _local_image(name: str, **kwargs: Any) -> targets.LocalImage:
    """Build a `LocalImage` from its name, with sane defaults.

    Build-specific information is left to the caller, as each image will
    require its own set of particularities.
    """
    image_info = _get_image_info(name)

    kwargs.setdefault("destination", constants.ISO_IMAGE_ROOT)
    kwargs.setdefault("dockerfile", constants.ROOT / "images" / name / "Dockerfile")
    kwargs.setdefault("repository", versions.METALK8S_REPOSITORY)
    kwargs.setdefault("task_dep", []).append("_image_mkdir_root")

    return targets.LocalImage(
        name=name,
        version=image_info.version,
        **kwargs,
    )


# }}}
# Container images to pull {{{
TO_PULL: Dict[str, targets.RemoteImage] = {}

# The bootstrap node imports them before it serves any image, to run the
# repositories Pod.
ARCHIVED_IMAGES: Tuple[str, ...] = ("pause", "nginx")

for repo, images in versions.IMGS_PER_REPOSITORY.items():
    for image_name in images:
        TO_PULL[image_name] = _remote_image(image_name, repo)

# }}}
# Container images to build {{{

# Images cached on the nodes, per node role: the boot cache image of a variant
# carries an archive of each image listed here, so that a node can restore them
# into containerd without reaching the registry.
#
# This is the authoritative list; keep it in sync with what a node of that role
# needs to boot. A name that is not saved on the ISO fails the build immediately.
BOOT_CACHE_VARIANTS: Dict[str, List[str]] = {
    # A node gets every variant its roles call for. Each one lists only what
    # the worker variant does not already carry, since every node is a worker.
    "control-plane": [
        "kube-apiserver",
        "kube-controller-manager",
        "kube-scheduler",
        "coredns",
        # cert-manager issues the registry certificates, so it runs before the
        # registry serves anything.
        "cert-manager-controller",
        "cert-manager-webhook",
        "cert-manager-cainjector",
        # Deploys the registry servers. Not only on the registry nodes: its
        # Deployment can land on any control plane node.
        "metalk8s-registry-operator",
    ],
    # Apart from the control plane: a node can hold the etcd role alone.
    "etcd": [
        "etcd",
    ],
    # Every node is a worker, and this is what lets one come back after it
    # lost its images while the registry is unreachable.
    "worker": [
        # Pinned as the containerd sandbox image: without it the kubelet
        # creates no sandbox, so not even a static pod would start.
        "pause",
        # The `apiserver-proxy` static pod: the kubelet reaches the API server
        # through it.
        "nginx",
        # calico-node reaches the API server through the `kubernetes`
        # ClusterIP, and the `kube-proxy` pod has an init container on
        # `alpine`.
        "kube-proxy",
        "alpine",
        # The calico-node init containers write the CNI config and plugins;
        # `calico` also runs `calico-kube-controllers`.
        "calico",
        "calico-third-party-cni-plugins",
        "calico-node",
        # Writes the containerd mirror configuration of the registry. It is
        # not in the host network, so it needs the CNI above.
        "file-reflector",
    ],
    "registry": [
        "metalk8s-registry-operator",
        "static-oci-registry",
        "metalk8s-registry-node-agent",
    ],
    # The salt-master static pod starts before Kubernetes does.
    "bootstrap": [
        "salt-master",
    ],
}

_BUILT_IMAGES: Tuple[targets.LocalImage, ...] = (
    _local_image(
        name="metalk8s-alert-logger",
        build_args={
            "TARGETOS": "linux",
            "TARGETARCH": "amd64",
        },
    ),
    _local_image(
        name="metalk8s-keepalived",
        build_args={
            "BASE_IMAGE": TO_PULL["alpine"].remote_fullname_digest,
            "BUILD_DATE": datetime.datetime.now(datetime.timezone.utc)
            .astimezone()
            .isoformat(),
            "VCS_REF": constants.GIT_REF or "<unknown>",
            "VERSION": versions.VERSION,
            "METALK8S_VERSION": versions.VERSION,
            "KEEPALIVED_VERSION": versions.KEEPALIVED_VERSION,
        },
    ),
    _local_image(
        name="salt-master",
        build_args={
            "BASE_IMAGE": versions.ROCKY_BASE_IMAGE,
            "BASE_IMAGE_SHA256": versions.ROCKY_BASE_IMAGE_9_SHA256,
            "SALT_VERSION": versions.SALT_VERSION,
        },
    ),
    _local_image(
        name="shell-ui",
        dockerfile=constants.ROOT / "shell-ui/Dockerfile",
        build_context=constants.ROOT / "shell-ui",
    ),
    _local_image(
        name="metalk8s-ui",
        build_context=targets.ExplicitContext(
            dockerfile=constants.ROOT / "images/metalk8s-ui/Dockerfile",
            base_dir=config.BUILD_ROOT,
            contents=[
                constants.UI_BUILD_ROOT.relative_to(config.BUILD_ROOT),
                constants.DOCS_BUILD_ROOT.relative_to(config.BUILD_ROOT),
                constants.SHELL_UI_BUILD_ROOT.relative_to(config.BUILD_ROOT),
                "metalk8s-ui-nginx.conf",
            ],
        ),
        build_args={
            "NGINX_IMAGE_VERSION": versions.NGINX_IMAGE_VERSION,
        },
        task_dep=["ui", "shell_ui", "doc"],
    ),
    _local_image(
        name="metalk8s-utils",
        build_args={
            "BASE_IMAGE": versions.ROCKY_BASE_IMAGE,
            "BASE_IMAGE_SHA256": versions.ROCKY_BASE_IMAGE_9_SHA256,
            "BUILD_DATE": datetime.datetime.now(datetime.timezone.utc)
            .astimezone()
            .isoformat(),
            "VCS_REF": constants.GIT_REF or "<unknown>",
            "METALK8S_VERSION": versions.VERSION,
            "K8S_SHORT_VERSION": versions.K8S_SHORT_VERSION,
            "K8S_VERSION": versions.K8S_VERSION,
            "ETCD_VERSION": f"v{versions.ETCD_VERSION}",
        },
    ),
    _local_image(
        name="metalk8s-operator",
        dockerfile=constants.METALK8S_OPERATOR_ROOT / "Dockerfile",
        build_context=constants.METALK8S_OPERATOR_ROOT,
        build_args={
            "BUILD_DATE": datetime.datetime.now(datetime.timezone.utc)
            .astimezone()
            .isoformat(),
            "VCS_REF": constants.GIT_REF or "<unknown>",
            "METALK8S_VERSION": versions.VERSION,
            "VERSION": versions.VERSION,
        },
    ),
    _local_image(
        name="storage-operator",
        dockerfile=constants.STORAGE_OPERATOR_ROOT / "Dockerfile",
        build_context=constants.STORAGE_OPERATOR_ROOT,
        build_args={
            "BUILD_DATE": datetime.datetime.now(datetime.timezone.utc)
            .astimezone()
            .isoformat(),
            "VCS_REF": constants.GIT_REF or "<unknown>",
            "METALK8S_VERSION": versions.VERSION,
            "VERSION": versions.VERSION,
        },
    ),
)

# The images a boot cache archive can be made from: those saved on the ISO.
CACHEABLE_IMAGES: Dict[str, Union[targets.RemoteImage, targets.LocalImage]] = {
    **TO_PULL,
    **{img.name: img for img in _BUILT_IMAGES},
}

TO_BUILD: Tuple[targets.LocalImage, ...] = _BUILT_IMAGES + tuple(
    _boot_cache_image(variant) for variant in BOOT_CACHE_VARIANTS
)
# }}}


__all__ = utils.export_only_tasks(__name__)
