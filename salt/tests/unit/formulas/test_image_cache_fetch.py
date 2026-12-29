"""Tests for the image cache a node upgraded from 134.0 fetches.

The cluster registry serves nothing yet when the upgrade fills the image cache
of the other nodes: they download the boot cache tarballs from the
repositories, then import them with `imagecachectl`.
"""

import re
from pathlib import Path
from typing import Any, Dict, Iterable, Tuple

import jinja2
import pytest

from tests.unit.formulas.fixtures.context import Context
from tests.unit.formulas.fixtures.rendered import (
    RenderedStates,
    required_states,
    requisite_states,
)

IMAGE_CACHE_FETCHED = Path("metalk8s/image-cache/fetched.sls")
VARIANTS = ("worker", "control-plane", "etcd", "registry", "bootstrap")
CACHE_DIRECTORY = "/var/lib/image-cache"
# `imagecachectl` writes it last, once a directory holds every archive.
SENTINEL = ".image-cache-agent.json"

DOWNLOAD_DIRECTORY_STATE = "Create the boot cache download directory"
CACHE_DIRECTORY_STATE = "Create the image cache directory"
COMMAND_STATE = "Install imagecachectl"
TIMER_STATE = "Ensure containerd image preload timer running"
IMPORT_STATE = "Import the fetched boot cache archives into containerd"
NO_FETCH_STATE = "No image cache to fetch"


def _fetch_states(variant: str) -> Tuple[str, str, str]:
    """Name the download, the import and the removal of one fetched variant."""
    return (
        f"Download the {variant} boot cache from the repositories",
        f"Import the fetched {variant} boot cache",
        f"Remove the downloaded {variant} boot cache",
    )


def _state_args(states: Dict[str, Any], state_id: str) -> Dict[str, Any]:
    """Return the arguments of a single-function state as one mapping."""
    (body,) = states[state_id].values()
    return {key: value for arg in body for key, value in arg.items()}


def _fetching_cases(
    rendered_states: RenderedStates,
) -> Iterable[Tuple[str, Dict[str, Any], Tuple[str, ...]]]:
    """Yield the cases that fetch a cache, with the variants each one expects."""
    for case_id, states in rendered_states:
        if NO_FETCH_STATE in states:
            continue
        expected: Tuple[str, ...] = ("worker", "control-plane", "etcd", "bootstrap")
        if "worker node" in case_id:
            expected = ("worker",)
        elif "etcd node" in case_id:
            expected = ("worker", "etcd")
        yield case_id, states, expected


def _archive(states: Dict[str, Any], variant: str, metalk8s_versions: Any) -> str:
    """Return where the tarball of a variant is downloaded to."""
    version = metalk8s_versions["images"][f"metalk8s-boot-cache-{variant}"]["version"]
    directory = _state_args(states, DOWNLOAD_DIRECTORY_STATE)["name"]
    return f"{directory}/metalk8s-boot-cache-{variant}-{version}.tar"


def _resource(variant: str, metalk8s_versions: Any) -> str:
    """Return the name of the ImageCache resource of a variant."""
    version = metalk8s_versions["images"][f"metalk8s-boot-cache-{variant}"]["version"]
    return f"{variant}-{version.replace('.', '-')}"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [IMAGE_CACHE_FETCHED], indirect=True)
def test_fetch_downloads_the_variants_of_the_node(
    rendered_states: RenderedStates, metalk8s_versions: Any
) -> None:
    """Check a node downloads the variants of its roles from the repositories.

    From the first Ready endpoint, into a directory only root writes to. A
    cache `imagecachectl` completed is not downloaded again when the upgrade
    is resumed.
    """
    checked = False

    for case_id, states, expected in _fetching_cases(rendered_states):
        declared = tuple(
            variant for variant in VARIANTS if _fetch_states(variant)[0] in states
        )
        assert declared == expected, f"fetches {declared} ({case_id})"

        directory = _state_args(states, DOWNLOAD_DIRECTORY_STATE)
        assert directory["user"] == "root", case_id
        assert directory["mode"] == "0700", case_id

        host = "10.0.0.2:8080" if "not Ready" in case_id else "51.68.68.162:8080"
        for variant in expected:
            archive = _archive(states, variant, metalk8s_versions)
            command = _state_args(states, _fetch_states(variant)[0])
            # Under the saltenv of the target version, which the case picks.
            url = rf"http://{re.escape(host)}/metalk8s-[\d.]+/boot-cache/"
            assert re.search(
                url + re.escape(archive.rpartition("/")[2]), command["name"]
            ), case_id
            assert f"--output {archive}" in command["name"], case_id
            assert "--retry " in command["name"], case_id
            sentinel = f"{CACHE_DIRECTORY}/{_resource(variant, metalk8s_versions)}"
            assert f"{sentinel}/{SENTINEL}" in command["unless"], case_id

        checked = True

    assert checked, "no rendering case fetches the cache"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [IMAGE_CACHE_FETCHED], indirect=True)
def test_fetch_imports_then_removes_each_tarball(
    rendered_states: RenderedStates, metalk8s_versions: Any
) -> None:
    """Check each tarball is imported, then removed before the next download.

    One tarball at a time on the disk. Nothing downloaded, nothing to import.
    """
    checked = False

    for case_id, states, expected in _fetching_cases(rendered_states):
        for variant in expected:
            download, fetched, removed = _fetch_states(variant)
            archive = _archive(states, variant, metalk8s_versions)

            args = _state_args(states, fetched)
            assert args["name"] == _resource(variant, metalk8s_versions), case_id
            assert args["source"] == archive, case_id
            assert args["cache_path"] == CACHE_DIRECTORY, case_id
            assert download in requisite_states(states, fetched, "onchanges")
            required = required_states(states, fetched)
            assert {CACHE_DIRECTORY_STATE, COMMAND_STATE} <= required, case_id

            assert _state_args(states, removed)["name"] == archive, case_id
            assert fetched in required_states(states, removed), case_id
            assert fetched in required_states(states, IMPORT_STATE), case_id

        for previous, variant in zip(expected, expected[1:]):
            download = _fetch_states(variant)[0]
            assert _fetch_states(previous)[2] in required_states(
                states, download
            ), f"'{download}' runs before the last tarball is removed ({case_id})"

        checked = True

    assert checked, "no rendering case fetches the cache"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [IMAGE_CACHE_FETCHED], indirect=True)
def test_fetch_imports_into_containerd_on_every_run(
    rendered_states: RenderedStates,
) -> None:
    """Check the import into containerd does not wait for a change.

    A resumed upgrade may find every cache filled by a run that stopped
    before that import.
    """
    checked = False

    for case_id, states, _ in _fetching_cases(rendered_states):
        assert "onchanges" not in _state_args(states, IMPORT_STATE), case_id
        assert TIMER_STATE in required_states(states, IMPORT_STATE), case_id
        checked = True

    assert checked, "no rendering case fetches the cache"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [IMAGE_CACHE_FETCHED], indirect=True)
def test_fetch_needs_a_ready_repositories_endpoint(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> None:
    """Check the fetch refuses to render with no Ready repositories endpoint."""
    template = environment.get_template(str(template_path))
    context = next(iter(render_contexts))
    for endpoint in context.data["pillar"]["metalk8s"]["endpoints"]["repositories"]:
        endpoint["ready"] = False

    with pytest.raises(Exception, match="No Ready repositories endpoint"):
        template.render(**context.data)


@pytest.mark.formulas
@pytest.mark.parametrize(
    "template_path",
    [IMAGE_CACHE_FETCHED, Path("metalk8s/image-cache/pulled.sls")],
    indirect=True,
)
def test_filling_needs_the_roles_of_the_node(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> None:
    """Check a node the pillar does not list fails, rather than cache nothing."""
    template = environment.get_template(str(template_path))
    context = next(iter(render_contexts))
    context.data["pillar"]["metalk8s"]["nodes"] = {}

    with pytest.raises(Exception, match="No boot cache variant"):
        template.render(**context.data)
