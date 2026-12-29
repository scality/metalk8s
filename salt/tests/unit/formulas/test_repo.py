"""Tests for the configuration of the repositories Pod.

nginx no longer serves the images of an ISO the cluster registry serves. It
still serves those of a legacy ISO (134.0 and older), from the registry
configuration that ISO's own saltenv wrote: a cluster upgraded from such a
version runs Pods that pull them until the ISO is removed.
"""

import re
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List
from unittest.mock import MagicMock

import jinja2
import pytest
import salt.utils.yaml  # type: ignore

from tests.unit.formulas.fixtures import salt as salt_fixtures
from tests.unit.formulas.fixtures.context import Context

REPO_CONFIGURED = Path("metalk8s/repo/configured.sls")
REPO_INSTALLED = Path("metalk8s/repo/installed.sls")
SALT_MASTER_INSTALLED = Path("metalk8s/salt/master/installed.sls")
NGINX_CONF = Path("metalk8s/repo/files/nginx.conf.j2")

# A location serving the boot cache tarballs of one ISO, and where it reads them.
BOOT_CACHE_LOCATION = re.compile(
    r"location ~ \^/(?P<env>\S+)/boot-cache/"
    r"\(metalk8s-boot-cache-\[a-z-\]\+-\[\^/\]\+\\\.tar\)\$ \{\s*"
    r"alias (?P<alias>\S+);"
)

CONFIG_DIR = "/var/lib/metalk8s/repositories/conf.d"
# Written by the saltenv of a legacy ISO, shared by the includes of every
# legacy ISO.
REGISTRY_VARIABLES = f"{CONFIG_DIR}/90-registry-config.inc"
REMOVE_VARIABLES = "Remove MetalK8s registry variables"
MANIFEST_STATE = "Install repositories manifest"
SALT_MASTER_STATE = "Install and start salt master manifest"
# A version no archive of any case is configured with.
UNCONFIGURED_ENV = "metalk8s-99.0.0"


def _include(env: str) -> str:
    return f"{CONFIG_DIR}/99-{env}-registry.inc"


def _remove_state(include: str) -> str:
    return f"Remove MetalK8s registry configuration '{include}'"


def _archive_envs(context: Context) -> Dict[bool, List[str]]:
    """Split the configured archives into OCI (True) and legacy (False) ones."""
    archives = context.data["salt"].metalk8s.get_archives()
    return {
        oci: sorted(env for env, info in archives.items() if info["oci"] == oci)
        for oci in (True, False)
    }


def _mocked_by(mock: MagicMock) -> property:
    """Return a property that stands for a mocked Salt function."""
    return property(lambda _: mock)


def _state_args(states: Dict[str, Any], state_id: str) -> Dict[str, Any]:
    """Merge the arguments of a single-function state into one dict."""
    (args,) = states[state_id].values()
    merged: Dict[str, Any] = {}
    for arg in args:
        merged.update(arg)
    return merged


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [REPO_CONFIGURED], indirect=True)
def test_legacy_archives_keep_their_registry_configuration(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Check only the includes of legacy archives, and their variables, stay.

    Those of an OCI archive or of an archive no longer configured go.
    """
    template = environment.get_template(str(template_path))
    checked = False

    for context in render_contexts:
        envs = _archive_envs(context)
        found = [_include(env) for env in envs[True] + envs[False] + [UNCONFIGURED_ENV]]
        monkeypatch.setattr(
            salt_fixtures.MODULE_MOCKS["file"],
            "find",
            _mocked_by(MagicMock(return_value=found)),
        )
        states = salt.utils.yaml.safe_load(template.render(**context.data))

        removed = {inc for inc in found if _remove_state(inc) in states}
        expected = {_include(env) for env in envs[True] + [UNCONFIGURED_ENV]}
        assert removed == expected, context.id

        if envs[False]:
            assert REMOVE_VARIABLES not in states, context.id
            checked = True
        else:
            assert REMOVE_VARIABLES in states, context.id

    assert checked, "no rendering case configures a legacy archive"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [REPO_INSTALLED], indirect=True)
def test_nginx_reloads_on_legacy_registry_configuration(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> None:
    """Check nginx restarts when a legacy saltenv writes its registry configuration.

    Optional files: the saltenv of the legacy ISO writes them, so they may not
    exist yet.
    """
    template = environment.get_template(str(template_path))
    checked = False

    for context in render_contexts:
        legacy = _archive_envs(context)[False]
        states = salt.utils.yaml.safe_load(template.render(**context.data))
        optional = _state_args(states, MANIFEST_STATE).get("config_files_opt") or []

        expected = [_include(env) for env in legacy]
        if legacy:
            expected.append(REGISTRY_VARIABLES)
            checked = True
        assert sorted(optional) == sorted(expected), context.id

    assert checked, "no rendering case configures a legacy archive"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [NGINX_CONF], indirect=True)
def test_boot_caches_are_served_from_the_iso(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> None:
    """Check nginx serves the boot cache tarballs of every OCI ISO, from the ISO.

    A node of a cluster upgraded from 134.0 fills its image cache from them,
    before the cluster registry serves anything. A legacy ISO ships no boot
    cache.
    """
    template = environment.get_template(str(template_path))
    checked = False

    for context in render_contexts:
        config = template.render(**context.data)
        served = {
            re.sub(r"\\(.)", r"\1", match["env"]): match["alias"]
            for match in BOOT_CACHE_LOCATION.finditer(config)
        }
        expected = {
            env: f"{archive['path']}/images/$1"
            for env, archive in context.data["archives"].items()
            if archive["oci"]
        }
        assert served == expected, context.id
        checked = checked or bool(expected)

    assert checked, "no rendering case has an OCI archive"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [REPO_CONFIGURED, NGINX_CONF], indirect=True)
def test_the_134_modules_can_configure_the_repositories(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Check these render before the modules of this version are synced.

    The `iso-manager.sh` of 134.0 applies `metalk8s.archives.configured` from
    this version with its own `get_archives`, which knows nothing of `oci`. The
    registry configuration of the running version has to survive it.
    """
    template = environment.get_template(str(template_path))

    for context in render_contexts:
        archives = {
            env: {key: value for key, value in info.items() if key != "oci"}
            for env, info in context.data["salt"].metalk8s.get_archives().items()
        }
        monkeypatch.setattr(
            salt_fixtures.MODULE_MOCKS["metalk8s"],
            "get_archives",
            _mocked_by(MagicMock(return_value=archives)),
        )
        monkeypatch.setattr(
            salt_fixtures.MODULE_MOCKS["file"],
            "find",
            _mocked_by(MagicMock(return_value=[_include(env) for env in archives])),
        )
        if "archives" in context.data:
            context.data["archives"] = archives

        rendered = template.render(**context.data)
        assert "Remove MetalK8s registry" not in rendered, context.id
        monkeypatch.undo()


@pytest.mark.formulas
@pytest.mark.parametrize(
    "template_path,state_id",
    [
        (REPO_INSTALLED, MANIFEST_STATE),
        (SALT_MASTER_INSTALLED, SALT_MASTER_STATE),
    ],
    indirect=["template_path"],
)
def test_static_pods_mount_the_iso_roots_in_a_stable_order(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
    state_id: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Check the manifest does not change from one run to the next.

    A reordered manifest restarts the Pod: that of the Salt master kills the
    upgrade it runs. The `unique` filter of Salt returns a set for a generator,
    whose order changes with each process.
    """
    template = environment.get_template(str(template_path))
    set_orders: List[Callable[[Any], Any]] = [
        lambda values: sorted(set(values)),
        lambda values: sorted(set(values), reverse=True),
    ]
    checked = False

    for context in render_contexts:
        roots = []
        for unique in set_orders:
            monkeypatch.setitem(environment.filters, "unique", unique)
            states = salt.utils.yaml.safe_load(template.render(**context.data))
            roots.append(_state_args(states, state_id)["context"]["iso_roots"])
        assert roots[0] == roots[1], context.id
        checked = checked or len(roots[0]) > 1

    assert checked, "no rendering case mounts two ISO roots"
