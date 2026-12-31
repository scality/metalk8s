# coding: utf-8

"""Unit tests for the tasks of `buildchain.image`."""

import re
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import pytest
from doit.task import dict_to_task  # type: ignore

from buildchain import config, constants, image, oci, versions
from buildchain.targets import RemoteImage

VARIANTS = sorted(image.BOOT_CACHE_VARIANTS)

# Every variant runs the whole suite: a new one is covered by declaring it.
variants = pytest.mark.parametrize("variant", VARIANTS)


def members_of(variant: str) -> List[Any]:
    """The images a variant caches, as image targets."""
    return [image.CACHEABLE_IMAGES[name] for name in image.BOOT_CACHE_VARIANTS[variant]]


class TestBootCacheVariants:
    """The manifest itself: every declared name must stay resolvable."""

    def test_members_are_saved_on_the_iso(self) -> None:
        for variant, members in image.BOOT_CACHE_VARIANTS.items():
            missing = [name for name in members if name not in image.CACHEABLE_IMAGES]
            assert not missing, f"variant {variant} lists unknown images: {missing}"

    def test_boot_cache_images_are_not_cacheable(self) -> None:
        # A boot cache made of boot caches would never be built.
        assert not any(
            name.startswith("metalk8s-boot-cache-") for name in image.CACHEABLE_IMAGES
        )

    def test_control_plane_nodes_cache_the_registry_operator(self) -> None:
        # Its Deployment can land on any of them, before the registry serves.
        assert (
            "metalk8s-registry-operator" in image.BOOT_CACHE_VARIANTS["control-plane"]
        )

    def test_every_variant_is_built(self) -> None:
        built = {img.name for img in image.TO_BUILD}
        for variant in image.BOOT_CACHE_VARIANTS:
            assert f"metalk8s-boot-cache-{variant}" in built

    def test_variant_versions_are_declared(self) -> None:
        # The version listing feeds the Salt `repo.images` map: a boot cache
        # image missing from it would break `build_image_name` at render time.
        for variant in image.BOOT_CACHE_VARIANTS:
            assert f"metalk8s-boot-cache-{variant}" in versions.CONTAINER_IMAGES_MAP


class TestNodeImageFullname:
    def test_remote_images_keep_their_upstream_name(self) -> None:
        assert image._node_image_fullname("etcd", "1.2.3") == (
            "registry.k8s.io/etcd:1.2.3"
        )

    def test_remote_names_are_used(self) -> None:
        assert image._node_image_fullname("calico-node", "1.2.3") == (
            "docker.io/calico/node:1.2.3"
        )

    def test_built_images_are_named_after_the_metalk8s_repository(self) -> None:
        assert image._node_image_fullname("salt-master", "1.2.3") == (
            f"{constants.METALK8S_REPOSITORY}/salt-master:1.2.3"
        )


class TestBootCacheRoot:
    """`doit clean` has to end with no `_build` left at all."""

    def test_the_staging_root_is_owned_by_a_task(self) -> None:
        # Each variant only cleans what it created. Without a task owning the
        # root, an empty `_build/boot-cache` survives the clean and keeps
        # the build root from being removed, which CI checks with
        # `./doit.sh clean && test ! -d _build`.
        task = image.task__image_boot_cache_mkdir_root()
        assert constants.BOOT_CACHE_ROOT in task["targets"]

    @variants
    def test_contexts_are_built_under_that_root(self, variant: str) -> None:
        task = image._boot_cache_context_task(variant)
        assert "_image_boot_cache_mkdir_root" in task["task_dep"]


class TestBootCacheContextTask:
    def test_unknown_image_is_a_clear_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(image.BOOT_CACHE_VARIANTS, "broken", ["not-saved"])
        with pytest.raises(ValueError, match="not-saved"):
            image._boot_cache_context_task("broken")

    @variants
    def test_one_archive_per_member(self, variant: str) -> None:
        task = image._boot_cache_context_task(variant)
        expected = [
            constants.BOOT_CACHE_ROOT
            / variant
            / "images"
            / f"{member.name}-{member.version}.tar"
            for member in members_of(variant)
        ]
        assert task["targets"] == expected

    @variants
    def test_archives_depend_on_the_layouts(self, variant: str) -> None:
        task = image._boot_cache_context_task(variant)
        assert task["file_dep"] == [
            member.layout_dirname / "index.json" for member in members_of(variant)
        ]

    @variants
    def test_archives_come_from_the_layouts_and_carry_the_node_name(
        self, variant: str
    ) -> None:
        task = image._boot_cache_context_task(variant)
        assert task["actions"][1:] == [
            (
                oci.write_docker_archive,
                [
                    member.layout_dirname,
                    image._node_image_fullname(member.name, member.version),
                    archive,
                ],
                {},
            )
            for member, archive in zip(
                members_of(variant), task["targets"], strict=True
            )
        ]

    @variants
    def test_prepare_purges_stale_archives(
        self, variant: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The whole context directory ends up in the image: an archive left
        # over from a previous version bump must not survive a re-run.
        monkeypatch.setattr(constants, "BOOT_CACHE_ROOT", tmp_path)
        task = image._boot_cache_context_task(variant)
        images_dir = tmp_path / variant / "images"
        images_dir.mkdir(parents=True)
        (images_dir / "etcd-0.0.0-stale.tar").touch()
        prepare = task["actions"][0]
        prepare()
        assert images_dir.is_dir()
        assert list(images_dir.iterdir()) == []


class TestBootCacheImage:
    @staticmethod
    def image_of(variant: str) -> Any:
        (img,) = (
            img
            for img in image.TO_BUILD
            if img.name == f"metalk8s-boot-cache-{variant}"
        )
        return img

    @variants
    def test_waits_for_its_context(self, variant: str) -> None:
        assert f"_image_boot_cache_context:{variant}" in self.image_of(variant).task_dep

    @variants
    def test_builds_from_the_assembled_context(self, variant: str) -> None:
        assert self.image_of(variant).build_context == (
            constants.BOOT_CACHE_ROOT / variant
        )

    @variants
    def test_archive_carries_the_node_name(self, variant: str) -> None:
        img = self.image_of(variant)
        assert img.archive_reference == image._node_image_fullname(
            img.name, img.version
        )


class TestArchives:
    """The images nodes import before the cluster registry runs."""

    def test_only_these_images_have_one(self) -> None:
        archives = {
            img.archive_filepath.name: img.archive_reference
            for img in TestOCILayouts.saved_images()
            if img.archive_reference
        }
        pause = versions.CONTAINER_IMAGES_MAP["pause"].version
        nginx = versions.CONTAINER_IMAGES_MAP["nginx"].version
        assert archives == {
            f"pause-{pause}.tar": f"registry.k8s.io/pause:{pause}",
            f"nginx-{nginx}.tar": f"docker.io/library/nginx:{nginx}",
            **{
                f"metalk8s-boot-cache-{variant}-{versions.VERSION}.tar": (
                    f"{constants.METALK8S_REPOSITORY}/metalk8s-boot-cache-{variant}"
                    f":{versions.VERSION}"
                )
                for variant in VARIANTS
            },
        }


def test_doit_accepts_the_actions() -> None:
    # It refuses some callables, like the built-in ones, and only once it runs.
    for img in TestOCILayouts.saved_images():
        assert dict_to_task({**img.task, "name": img.name}).actions


class TestOCILayouts:
    """The ISO holds every image as an OCI layout, under its full name."""

    @staticmethod
    def saved_images() -> List[Any]:
        return [*image.TO_PULL.values(), *image.TO_BUILD]

    def test_every_saved_image_gets_one(self) -> None:
        for img in self.saved_images():
            assert img.layout_dirname / "index.json" in img.task["targets"]

    def test_built_images_are_named_after_the_metalk8s_repository(self) -> None:
        # Boot cache images included: they are built locally too.
        for img in image.TO_BUILD:
            assert img.layout_dirname == (
                constants.ISO_IMAGE_ROOT / constants.METALK8S_REPOSITORY / img.name
            )

    def test_layouts_do_not_overlap(self) -> None:
        layouts = [img.layout_dirname for img in self.saved_images()]
        assert len(set(layouts)) == len(layouts)
        for layout in layouts:
            assert not any(layout in other.parents for other in layouts)


class TestSaltImageNames:
    """Salt refers to an image by the name its OCI layout is served under."""

    SALT_IMAGES = versions.SALT_VERSIONS_JSON["images"]

    def test_every_image_is_named_after_its_layout(self) -> None:
        for img in TestOCILayouts.saved_images():
            layout = img.layout_dirname.relative_to(constants.ISO_IMAGE_ROOT)
            assert self.SALT_IMAGES[img.name]["image"] == str(layout), img.name

    def test_every_image_known_to_salt_is_on_the_iso(self) -> None:
        saved = {img.name for img in TestOCILayouts.saved_images()}
        unknown = sorted(set(self.SALT_IMAGES) - saved)
        assert not unknown, f"not on the ISO: {unknown}"


class TestManifestImages:
    """What Salt deploys only names images the ISO serves.

    Offline CI only catches the images a scenario pulls, not those passed in
    arguments for later, like the cert-manager ACME solver.
    """

    SALT_ROOT = constants.ROOT / "salt"
    SERVED: Dict[str, Optional[str]] = {
        f"{img['image']}:{img['version']}": versions.CONTAINER_IMAGES_MAP[name].digest
        for name, img in versions.SALT_VERSIONS_JSON["images"].items()
    }
    HOSTS = sorted({ref.split("/", 1)[0] for ref in SERVED})
    REFERENCE = re.compile(
        r"(?<![\w./:-])((?:{})/[\w./-]+(?::[\w.-]+)?(?:@sha256:[0-9a-f]{{64}})?)".format(
            "|".join(map(re.escape, HOSTS))
        )
    )
    IMAGE_FIELD = re.compile(r"^[ \t]*(?:-[ \t]*)?image:[ \t]*['\"]?([^\s'\"]+)", re.M)

    @classmethod
    def salt_files(cls) -> Iterator[Tuple[Path, str]]:
        for path in sorted(cls.SALT_ROOT.rglob("*")):
            if path.is_file() and cls.SALT_ROOT / "tests" not in path.parents:
                yield path, path.read_text(errors="ignore")

    @classmethod
    def unserved(cls, ref: str) -> bool:
        name, _, digest = ref.partition("@")
        return name not in cls.SERVED or bool(digest) and cls.SERVED[name] != digest

    def test_references_on_a_known_host_are_served(self) -> None:
        found = [
            f"{path.relative_to(constants.ROOT)}: {ref}"
            for path, text in self.salt_files()
            for ref in self.REFERENCE.findall(text)
        ]
        assert found, "the scan found no image at all"
        unserved = [line for line in found if self.unserved(line.split(": ")[1])]
        assert not unserved, f"not served by the ISO: {unserved}"

    def test_literal_image_fields_are_served(self) -> None:
        unserved = [
            f"{path.relative_to(constants.ROOT)}: {ref}"
            for path, text in self.salt_files()
            for ref in self.IMAGE_FIELD.findall(text)
            if "{" not in ref and self.unserved(ref)
        ]
        assert not unserved, f"not served by the ISO: {unserved}"


class TestCheckImagePins:
    OTHER_DIGEST = "sha256:" + "f" * 64

    @pytest.fixture(name="checked")
    def fixture_checked(self, monkeypatch: pytest.MonkeyPatch) -> List[str]:
        """The images whose tag gets looked up, all found as pinned."""
        checked: List[str] = []

        def digest_of_tag(img: RemoteImage) -> str:
            checked.append(img.name)
            return str(img.digest)

        monkeypatch.setattr(RemoteImage, "digest_of_tag", digest_of_tag)
        return checked

    @staticmethod
    def current_pins() -> Dict[str, Tuple[str, Optional[str]]]:
        return {img.name: (img.version, img.digest) for img in image.TO_PULL.values()}

    def test_every_image_without_a_base(self, checked: List[str]) -> None:
        assert image._check_image_pins(base="")
        assert sorted(checked) == sorted(image.TO_PULL)

    def test_only_the_changed_pins_with_a_base(
        self, checked: List[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        previous = self.current_pins()
        previous["pause"] = ("0.0.1", previous["pause"][1])
        del previous["nginx"]
        monkeypatch.setattr(image, "_image_pins_at", lambda _: previous)
        assert image._check_image_pins(base="origin/main")
        assert sorted(checked) == ["nginx", "pause"]

    def test_nothing_when_no_pin_changed(
        self, checked: List[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(image, "_image_pins_at", lambda _: self.current_pins())
        assert image._check_image_pins(base="origin/main")
        assert not checked

    def test_a_moved_tag_fails(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(RemoteImage, "digest_of_tag", lambda _: self.OTHER_DIGEST)
        assert not image._check_image_pins(base="")
        assert f"points to {self.OTHER_DIGEST}" in capsys.readouterr().out

    def test_pins_are_read_from_versions_py_at_the_revision(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = (
            "from collections import namedtuple\n"
            "Image = namedtuple('Image', ('name', 'version', 'digest'))\n"
            "CONTAINER_IMAGES = (Image('pause', '3.9', 'sha256:abc'),)\n"
        )
        commands: List[List[str]] = []

        def run(command: List[str], **_: Any) -> subprocess.CompletedProcess:
            commands.append(command)
            return subprocess.CompletedProcess(command, 0, source, "")

        monkeypatch.setattr(image.subprocess, "run", run)
        assert image._image_pins_at("origin/main") == {"pause": ("3.9", "sha256:abc")}
        assert commands[0][-2:] == [
            "show",
            "origin/main:buildchain/buildchain/versions.py",
        ]

    def test_an_unknown_revision_is_an_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def run(command: List[str], **_: Any) -> subprocess.CompletedProcess:
            return subprocess.CompletedProcess(command, 128, "", "bad revision")

        monkeypatch.setattr(image.subprocess, "run", run)
        with pytest.raises(RuntimeError, match="bad revision"):
            image._image_pins_at("nope")
