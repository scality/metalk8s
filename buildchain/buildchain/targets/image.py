# coding: utf-8


"""Base class for container images."""

import abc
import operator
from pathlib import Path
from typing import Any, List, Optional

from buildchain import constants
from buildchain import coreutils
from buildchain import oci
from buildchain import types

from . import base


class ContainerImage(base.AtomicTarget):
    """A container image."""

    def __init__(
        self,
        name: str,
        version: str,
        destination: Path,
        archive_reference: Optional[str] = None,
        **kwargs: Any,
    ):
        """Initialize a container image.

        Arguments:
            name:              image name
            version:           image version
            destination:       save location for the image
            archive_reference: if set, also save the image as a Docker archive,
                               written from its OCI layout, under this exact
                               reference: importing the archive makes the image
                               available under that name, with no re-tagging

        Keyword Arguments:
            They are passed to `Target` init method.
        """
        self._name = name
        self._version = version
        self._dest = destination
        self._archive_reference = archive_reference
        super().__init__(task_name=name, **kwargs)

    name = property(operator.attrgetter("_name"))
    version = property(operator.attrgetter("_version"))
    archive_reference = property(operator.attrgetter("_archive_reference"))

    @property
    def dest_dir(self) -> Path:
        """Path to the destination directory."""
        return self._dest

    @property
    @abc.abstractmethod
    def layout_dirname(self) -> Path:
        """Directory of the image OCI layout.

        It is named after the image full name, registry host included: the name
        static-oci-registry looks the image up by.
        """

    @property
    def archive_filepath(self) -> Path:
        """Path of the image archive, when saved as one."""
        return self.dest_dir / f"{self.name}-{self.version}.tar"

    @property
    def tag(self) -> str:
        """Image tag."""
        return f"{self.name}:{self.version}"

    def show(self, command: str) -> str:
        """Return a description of the task."""
        return f"{command: <{constants.CMD_WIDTH}} {self.tag}"

    def saved_as(self, write_layout: List[types.Action]) -> types.TaskDict:
        """Return the part of the task saving the image on the disk.

        Arguments:
            write_layout: actions writing the OCI layout of the image
        """
        saved: types.TaskDict = {
            "actions": [self.prepare_layout, *write_layout],
            "targets": [self.layout_dirname / "index.json"],
            "clean": [self.clean_layout],
        }
        if self.archive_reference is not None:
            arguments = [
                self.layout_dirname,
                self.archive_reference,
                self.archive_filepath,
            ]
            saved["actions"].append((oci.write_docker_archive, arguments, {}))
            saved["targets"].append(self.archive_filepath)
            saved["clean"].append(self.clean_archive)
        return saved

    def prepare_layout(self) -> None:
        """Make room for skopeo to write the OCI layout.

        skopeo adds to an existing layout, which would ship the previous
        version along, and fails if the parent directory does not exist.
        """
        coreutils.rm_rf(self.layout_dirname)
        self.layout_dirname.parent.mkdir(parents=True, exist_ok=True)

    def clean_layout(self) -> None:
        """Delete the OCI layout, and the parent directories it leaves empty."""
        coreutils.rm_rf(self.layout_dirname)
        directory = self.layout_dirname.parent
        while (
            directory != self.dest_dir
            and directory.is_dir()
            and not any(directory.iterdir())
        ):
            directory.rmdir()
            directory = directory.parent

    def clean_archive(self) -> None:
        """Delete the image archive."""
        self.archive_filepath.unlink(missing_ok=True)
