"""Tests for the delivery of the sparse volume `systemd` unit.

The rendering tests only prove that a template can be rendered. Here we check that the
`highstate` writes the unit template on every node, without ever preparing a volume, and
that `systemd` is reloaded after the unit file changes.
"""

from pathlib import Path

import pytest

from tests.unit.formulas.fixtures.rendered import (
    RenderedStates,
    requisite_states,
)

NODE_ROLE = Path("metalk8s/roles/node/init.sls")
VOLUMES_INSTALLED = Path("metalk8s/volumes/installed.sls")

RELOAD_STATE = "Reload systemd for the sparse volume unit"
UNIT_STATE = "Set up systemd template unit for sparse loop device provisioning"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [NODE_ROLE], indirect=True)
def test_node_role_installs_volumes_without_preparing_them(
    rendered_states: RenderedStates,
) -> None:
    """Check the node role delivers the unit file but never formats a device."""
    checked = False

    for case_id, states in rendered_states:
        included = states["include"]
        assert "metalk8s.volumes.installed" in included, (
            "the highstate does not write the sparse volume unit on nodes without a"
            f" new volume ({case_id})"
        )
        for forbidden in ["metalk8s.volumes", "metalk8s.volumes.prepared"]:
            assert forbidden not in included, (
                f"'{forbidden}' in the highstate could format a device whose path"
                f" changed ({case_id})"
            )

        checked = True

    assert checked, "no rendering case for the node role, nothing was checked"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [VOLUMES_INSTALLED], indirect=True)
def test_unit_file_change_reloads_systemd(
    rendered_states: RenderedStates,
) -> None:
    """Check a change to the unit file reloads `systemd`."""
    checked = False

    for case_id, states in rendered_states:
        assert RELOAD_STATE in states, f"no '{RELOAD_STATE}' state ({case_id})"
        assert UNIT_STATE in requisite_states(
            states, RELOAD_STATE, "onchanges"
        ), f"a change to '{UNIT_STATE}' does not reload systemd ({case_id})"

        checked = True

    assert checked, "no rendering case for the volumes install, nothing was checked"
