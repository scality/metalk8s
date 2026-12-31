# coding: utf-8

"""Unit tests for `buildchain.docker_command`."""

import io
import subprocess
import tarfile
from pathlib import Path
from typing import Any, Dict, List

import pytest

from buildchain import docker_command
from buildchain.targets.local_image import ExplicitContext, LocalImage


class FakeDocker:
    """Record the docker commands, and fail those given a return code."""

    def __init__(self) -> None:
        self.commands: List[List[str]] = []
        self.inputs: List[Any] = []
        self.failures: Dict[str, int] = {}

    def __call__(self, command: List[str], **kwargs: Any) -> Any:
        self.commands.append(command[1:])
        self.inputs.append(kwargs.get("input"))
        returncode = self.failures.get(command[2], 0)
        return subprocess.CompletedProcess(command, returncode, b"", b"the reason")


@pytest.fixture(name="docker")
def fixture_docker(monkeypatch: pytest.MonkeyPatch) -> FakeDocker:
    docker = FakeDocker()
    monkeypatch.setattr(subprocess, "run", docker)
    return docker


def make_image(tmp_path: Path, **kwargs: Any) -> LocalImage:
    return LocalImage(
        name="some-image",
        version="1.0.0",
        destination=tmp_path,
        repository="registry.invalid/project",
        **kwargs,
    )


class TestBuildLayout:
    def test_builds_the_context_into_the_layout(
        self, tmp_path: Path, docker: FakeDocker
    ) -> None:
        image = make_image(
            tmp_path,
            dockerfile=tmp_path / "Dockerfile",
            build_context=tmp_path / "context",
            build_args={"VERSION": "1.0.0"},
        )
        docker_command.docker_build_layout(image)

        (command,) = docker.commands
        assert command[:2] == ["buildx", "build"]
        assert command[-1] == str(tmp_path / "context")
        assert f"--file={tmp_path / 'Dockerfile'}" in command
        assert "--build-arg=VERSION=1.0.0" in command
        assert f"--output=type=oci,tar=false,dest={image.layout_dirname}" in command
        # The registry looks the version up in the layout, from this tag.
        assert "--tag=registry.invalid/project/some-image:1.0.0" in command
        # An attestation would turn the image into an index.
        assert "--provenance=false" in command

    def test_sends_an_explicit_context(
        self, tmp_path: Path, docker: FakeDocker
    ) -> None:
        (tmp_path / "Dockerfile").touch()
        (tmp_path / "file").touch()
        image = make_image(
            tmp_path,
            build_context=ExplicitContext(tmp_path / "Dockerfile", tmp_path, ["file"]),
        )
        docker_command.docker_build_layout(image)

        assert docker.commands[0][-1] == "-"
        with tarfile.open(fileobj=io.BytesIO(docker.inputs[0])) as context:
            assert context.getnames() == ["Dockerfile", "file"]
        # Buildx recognizes an archive from its first record only: with an extended
        # header there, it takes the archive for a Dockerfile.
        assert docker.inputs[0][156:157] == tarfile.REGTYPE

    def test_leaves_only_the_layout(self, tmp_path: Path, docker: FakeDocker) -> None:
        image = make_image(tmp_path, dockerfile=tmp_path / "Dockerfile")
        (image.layout_dirname / "ingest").mkdir(parents=True)
        docker_command.docker_build_layout(image)
        assert list(image.layout_dirname.iterdir()) == []

    def test_a_failed_build_is_an_error(
        self, tmp_path: Path, docker: FakeDocker
    ) -> None:
        docker.failures["build"] = 1
        with pytest.raises(RuntimeError, match="the reason"):
            docker_command.docker_build_layout(
                make_image(tmp_path, dockerfile=tmp_path / "Dockerfile")
            )


class TestCreateBuilder:
    def test_reuses_the_existing_one(self, docker: FakeDocker) -> None:
        docker_command.create_builder()
        assert [command[1] for command in docker.commands] == ["inspect"]

    def test_creates_a_missing_one(self, docker: FakeDocker) -> None:
        docker.failures["inspect"] = 1
        docker_command.create_builder()
        assert docker.commands[-1][:2] == ["buildx", "create"]
        # The default one cannot write a layout with every image store.
        assert "--driver=docker-container" in docker.commands[-1]
