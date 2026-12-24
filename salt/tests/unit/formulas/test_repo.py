"""Tests for the configuration of the repositories Pod.

nginx no longer serves the images of an ISO the cluster registry serves. It
still serves those of a legacy ISO (134.0 and older), from the registry
configuration that ISO's own saltenv wrote: a cluster upgraded from such a
version runs Pods that pull them until the ISO is removed.
"""

from pathlib import Path
from typing import Any, Dict, Iterable, List
from unittest.mock import MagicMock

import jinja2
import pytest
import salt.utils.yaml  # type: ignore

from tests.unit.formulas.fixtures import salt as salt_fixtures
from tests.unit.formulas.fixtures.context import Context

REPO_CONFIGURED = Path("metalk8s/repo/configured.sls")
REPO_INSTALLED = Path("metalk8s/repo/installed.sls")

CONFIG_DIR = "/var/lib/metalk8s/repositories/conf.d"
# Written by the saltenv of a legacy ISO, shared by the includes of every
# legacy ISO.
REGISTRY_VARIABLES = f"{CONFIG_DIR}/90-registry-config.inc"
REMOVE_VARIABLES = "Remove MetalK8s registry variables"
MANIFEST_STATE = "Install repositories manifest"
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
