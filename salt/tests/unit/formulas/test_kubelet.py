"""Tests for the requisites of the kubelet states.

The rendering tests only prove that a template can be rendered. Here we check that
`systemd` is reloaded after a kubelet drop-in changes and before the kubelet starts.

Salt only reloads `systemd` before a start when it reports `NeedDaemonReload`, and
`systemd` does not report a new drop-in directory for a unit it keeps loaded. It keeps
`kubelet.service` loaded once another unit references it, so without an explicit reload
the kubelet may start without its drop-ins: no static pods, no API server.
"""

from pathlib import Path
from typing import Any, Dict, Set

import pytest

from tests.unit.formulas.fixtures.rendered import (
    RenderedStates,
    requisite_states,
)

KUBELET_STANDALONE = Path("metalk8s/kubernetes/kubelet/standalone.sls")
KUBELET_CONFIGURED = Path("metalk8s/kubernetes/kubelet/configured.sls")

RELOAD_STATE = "Reload systemd for the kubelet drop-ins"
KUBELET_STATE = "Ensure kubelet running"

STANDALONE_DROPIN_STATE = "Configure kubelet service as standalone"
CONFIGURED_DROPIN_STATE = "Configure kubelet service"


def _reload_triggers(states: Dict[str, Any]) -> Set[str]:
    """List the states that trigger the reload, declared from either side."""
    triggers = requisite_states(states, RELOAD_STATE, "onchanges")
    triggers |= {
        state_id
        for state_id, state_body in states.items()
        # NOTE: Skip the `include` list, it is not a state.
        if isinstance(state_body, dict)
        and RELOAD_STATE in requisite_states(states, state_id, "onchanges_in")
    }
    return triggers


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [KUBELET_STANDALONE], indirect=True)
def test_standalone_reloads_systemd_before_the_kubelet(
    rendered_states: RenderedStates,
) -> None:
    """Check the standalone drop-in reloads `systemd` before the kubelet starts."""
    checked = False

    for case_id, states in rendered_states:
        assert RELOAD_STATE in states, f"no '{RELOAD_STATE}' state ({case_id})"
        assert STANDALONE_DROPIN_STATE in _reload_triggers(states), (
            f"a change to '{STANDALONE_DROPIN_STATE}' does not reload systemd, the"
            f" kubelet could start without it ({case_id})"
        )
        assert KUBELET_STATE in requisite_states(states, RELOAD_STATE, "require_in"), (
            f"'{RELOAD_STATE}' is not ordered before '{KUBELET_STATE}', the kubelet"
            f" could start before systemd sees its drop-ins ({case_id})"
        )

        checked = True

    assert checked, "no rendering case for the standalone kubelet, nothing was checked"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [KUBELET_CONFIGURED], indirect=True)
def test_configured_drop_in_reloads_systemd(
    rendered_states: RenderedStates,
) -> None:
    """Check the MetalK8s drop-in also reloads `systemd` when it changes."""
    checked = False

    for case_id, states in rendered_states:
        assert CONFIGURED_DROPIN_STATE in _reload_triggers(states), (
            f"a change to '{CONFIGURED_DROPIN_STATE}' does not reload systemd, the"
            f" kubelet could start without it ({case_id})"
        )

        checked = True

    assert checked, "no rendering case for the configured kubelet, nothing was checked"
