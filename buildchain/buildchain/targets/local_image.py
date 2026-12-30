# coding: utf-8


"""Provides container image construction.

The images are built from a local Dockerfile.
Then, they are tagged and optionally saved on the disk.

All of these actions are done by a single task.
"""

from io import BytesIO
import operator
import os
import re
from pathlib import Path
import tarfile
from typing import Any, Dict, List, Optional, Union

from doit.tools import config_changed  # type: ignore

from buildchain import constants
from buildchain import coreutils
from buildchain import docker_command
from buildchain import types

from . import base
from . import image


class ExplicitContext:  # pylint: disable=too-few-public-methods
    """An explicit build context, to pass to a `LocalImage` target."""

    def __init__(
        self, dockerfile: Path, base_dir: Path, contents: List[Union[str, Path]]
    ) -> None:
        self.dockerfile = dockerfile
        self.base_dir = base_dir
        self.contents = contents

    def build_tar(self) -> BytesIO:
        """Build a tar archive in memory for this `docker build` context."""
        fileobj = BytesIO()
        with tarfile.open(fileobj=fileobj, mode="w") as tar:
            tar.add(str(self.dockerfile), arcname="Dockerfile")
            for item in self.contents:
                tar.add(str(self.base_dir / item), arcname=str(item))
        fileobj.seek(0)
        return fileobj


class LocalImage(image.ContainerImage):
    """A locally built container image."""

    def __init__(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        name: str,
        version: str,
        destination: Path,
        dockerfile: Optional[Path] = None,
        build_context: Optional[Union[Path, ExplicitContext]] = None,
        build_args: Optional[Dict[str, Any]] = None,
        repository: Optional[str] = None,
        **kwargs: Any,
    ):
        """Initialize a local container image.

        Arguments:
            name:              image name
            version:           image version
            dockerfile:        path to the Dockerfile
            destination:       where to save the result
            build_context:     path to the build context, or an ExplicitContext
                               instance (defaults to the directory containing
                               the Dockerfile)
            build_args:        build arguments
            repository:        if set, save the image as an OCI layout named
                               after `<repository>/<name>`

        Keyword Arguments:
            They are passed to `ContainerImage` init method.
        """
        self._build_context: Union[Path, ExplicitContext]
        if isinstance(build_context, ExplicitContext):
            self._custom_context = True
            self._dockerfile = build_context.dockerfile
            self._build_context = build_context
        else:
            self._custom_context = False
            if dockerfile is None:
                raise ValueError(
                    "Must provide a `dockerfile` if `build_context` is not "
                    "an `ExplicitContext`"
                )
            self._dockerfile = dockerfile
            self._build_context = build_context or self.dockerfile.parent

        self._repository = repository
        self._build_args = build_args or {}
        kwargs.setdefault("file_dep", []).append(self.dockerfile)
        kwargs.setdefault("task_dep", []).append("check_for:skopeo")
        kwargs.setdefault("calc_dep", []).append(f"_image_calc_build_deps:{name}")
        super().__init__(name=name, version=version, destination=destination, **kwargs)

    dockerfile = property(operator.attrgetter("_dockerfile"))
    repository = property(operator.attrgetter("_repository"))
    build_context = property(operator.attrgetter("_build_context"))
    custom_context = property(operator.attrgetter("_custom_context"))
    build_args = property(operator.attrgetter("_build_args"))
    dep_re = re.compile(r"^\s*(COPY|ADD)( --[^ ]+)* (?P<src>[^ ]+) (?P<dst>[^ ]+)\s*$")

    @property
    def layout_dirname(self) -> Path:
        if self._repository is None:
            raise ValueError(f"{self.name} has no repository to name its OCI layout")
        return self.dest_dir.joinpath(self._repository, self.name)

    def load_deps_from_dockerfile(self) -> Dict[str, Any]:
        """Compute file dependencies from Dockerfile."""
        dep_keywords = ("COPY", "ADD")

        with self.dockerfile.open("r", encoding="utf8") as dockerfile:
            docker_lines = dockerfile.readlines()

        if self.custom_context:
            search_path = self.build_context.base_dir
        else:
            search_path = self.build_context

        dep_matches = [
            self.dep_re.match(line.strip())
            for line in docker_lines
            if line.lstrip().startswith(dep_keywords)
        ]
        deps = []
        for match in dep_matches:
            if match is None:
                continue
            deps.extend(self._expand_dep(search_path / match.group("src")))

        # NOTE: we **must** convert to string here, otherwise the serialization
        # fails and the build exits with return code 3.
        return {"file_dep": list(map(str, deps))}

    @property
    def task(self) -> types.TaskDict:
        task = self.basic_task
        task.update(
            {
                "title": lambda _: self.show("IMG BUILD"),
                "doc": f"Build {self.name} container image.",
                "actions": [(docker_command.docker_build, [self], {})],
                "uptodate": [
                    (docker_command.docker_image_exists, [self.tag], {}),
                    # Docker may still hold this version from an earlier build,
                    # while the OCI layout holds another one.
                    config_changed(self.version),
                ],
            }
        )
        if self.repository is not None:
            saved = self.saved_as(self._write_layout())
            task.update(saved, actions=[*task["actions"], *saved["actions"]])
        return task

    @property
    def calc_deps_task(self) -> types.TaskDict:
        """A task used to compute dependencies from the Dockerfile and build context."""
        task = base.Target(
            task_name=self.name,
            file_dep=[self.dockerfile],
            task_dep=self.task_dep,
        ).basic_task
        task["title"] = lambda _: f"{'CALC DEPS': <{constants.CMD_WIDTH}} {self.name}"
        task["actions"] = [self.load_deps_from_dockerfile]
        return task

    def _write_layout(self) -> List[types.Action]:
        """Return the actions used to save the image as an OCI layout."""
        cmd = list(constants.SKOPEO_COPY_OCI_ARGS)
        docker_host = os.getenv("DOCKER_HOST")
        if docker_host is not None:
            cmd.extend(["--src-daemon-host", f"http://{docker_host}"])
        cmd.append(f"docker-daemon:{self.tag}")
        cmd.append(f"oci:{self.layout_dirname}:{self.version}")
        return [cmd]

    @staticmethod
    def _expand_dep(dep: Path) -> List[Path]:
        """Expand a Dockerfile dependency path to regular files."""
        # Simple file
        if dep.is_file():
            return [dep]
        # Directory or `.`
        if dep.is_dir():
            return list(coreutils.ls_files_rec(dep))
        # Globs - `*` or specific e.g. `*.py`, `*.repo`
        all_deps = []
        for sub_path in dep.parent.glob(dep.name):
            if sub_path.is_file():
                all_deps.append(sub_path)
            elif sub_path.is_dir():
                all_deps.extend(coreutils.ls_files_rec(sub_path))
        return all_deps
