"""Tests for how an upgrade brings up the cluster registry.

A cluster upgraded from 134.0 has no registry: before any Pod of the target
version is scheduled, every node gets its boot caches, then the registry
comes up, and only then the operators that pull their images through it.
"""

from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, Set, Tuple

import jinja2
import pytest
import salt.utils.yaml  # type: ignore

from tests.unit.formulas.fixtures.context import Context
from tests.unit.formulas.fixtures.rendered import required_states, requisite_states

UPGRADE_PRE = Path("metalk8s/orchestrate/upgrade/pre.sls")
SYNC_STATE = "Sync the modules of the nodes to fill"
FILL_STATE = "Fill the image cache of the other nodes"
REGISTRY_STATE = "Deploy the cluster registry"
REGISTRY_SLS = "metalk8s.addons.metalk8s-registry-operator.deployed"
FETCHED_SLS = "metalk8s.image-cache.fetched"
# What pulls images of the target version through the registry.
PULLING_SLS = (
    # Salt matches the exact SLS, not those it includes: this one holds the
    # Deployment.
    "metalk8s.addons.metalk8s-operator.deployed.manifests",
    "metalk8s.addons.metalk8s-operator.deployed",
    "metalk8s.addons.image-cache-agent.deployed",
)


def _state_args(states: Dict[str, Any], state_id: str) -> Dict[str, Any]:
    """Return the arguments of a single-function state as one mapping."""
    (body,) = states[state_id].values()
    return {key: value for arg in body for key, value in arg.items()}


def _rendered(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> Iterator[Tuple[str, Dict[str, Any], Dict[str, Any]]]:
    """Yield each case with its states and its `metalk8s` pillar."""
    template = environment.get_template(str(template_path))
    for context in render_contexts:
        states = salt.utils.yaml.safe_load(template.render(**context.data))
        yield context.id, states, context.data["pillar"]["metalk8s"]


def _fetching_nodes(pillar: Dict[str, Any]) -> Set[str]:
    """Return the nodes that completed a deployment, but the bootstrap one.

    The bootstrap node filled its cache from the ISO already, and a node
    never deployed pulls its cache from the registry when it is.
    """
    return {
        node
        for node, info in pillar["nodes"].items()
        if info.get("version_applied") and "bootstrap" not in info["roles"]
    }


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [UPGRADE_PRE], indirect=True)
def test_the_registry_comes_up_once_every_node_has_its_cache(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> None:
    """Check the registry is deployed after the fill, before what pulls from it.

    cert-manager and the registry operator start on any control plane node
    from its boot caches, and the registry then serves everything else. The
    nodes to fill still hold the modules of the version they run, which lack
    the state that imports a boot cache.
    """
    checked: Set[str] = set()

    for case_id, states, pillar in _rendered(
        environment, render_contexts, template_path
    ):
        if "Registry Ready" in case_id:
            continue

        expected = _fetching_nodes(pillar)
        if expected:
            args = _state_args(states, FILL_STATE)
            assert args["sls"] == [FETCHED_SLS], case_id
            assert set(args["tgt"].split(",")) == expected, case_id
            assert args["tgt_type"] == "list", case_id
            assert args.get("timeout"), f"a fill with the default timeout ({case_id})"
            assert SYNC_STATE in required_states(states, FILL_STATE), case_id
            sync = _state_args(states, SYNC_STATE)
            assert sync["name"] == "saltutil.sync_all", case_id
            assert sync["kwarg"] == {"saltenv": args["saltenv"]}, case_id
            assert (sync["tgt"], sync["tgt_type"]) == (args["tgt"], "list"), case_id
            checked.add("fill")
        else:
            assert FILL_STATE not in states, f"fills no node ({case_id})"
            assert SYNC_STATE not in states, case_id

        args = _state_args(states, REGISTRY_STATE)
        assert args["name"] == "state.orchestrate", case_id
        assert args["mods"] == [REGISTRY_SLS], case_id
        required = required_states(states, REGISTRY_STATE)
        if expected:
            assert FILL_STATE in required, case_id
        for state_id in [s for s in states if s.endswith(" has the registry role")]:
            # The Registry selects its nodes by this role.
            assert state_id in required, case_id
        assert set(PULLING_SLS) <= requisite_states(
            states, REGISTRY_STATE, "require_in"
        ), f"an operator may pull before the registry is up ({case_id})"
        checked.add("registry")

    assert checked == {"fill", "registry"}, f"only checked {checked}"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [UPGRADE_PRE], indirect=True)
def test_a_ready_registry_is_left_alone(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> None:
    """Check a resumed upgrade neither fills the caches nor deploys the registry.

    The registry serves the images already, and the deployment of each node
    applies the rest.
    """
    checked = False

    for case_id, states, _ in _rendered(environment, render_contexts, template_path):
        if "Registry Ready" not in case_id:
            continue
        assert FILL_STATE not in states, case_id
        assert REGISTRY_STATE not in states, case_id
        checked = True

    assert checked, "no rendering case has a Ready registry"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [UPGRADE_PRE], indirect=True)
def test_a_resumed_upgrade_uncordons_what_it_needs_first(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
) -> None:
    """Check the nodes an interrupted upgrade left drained can run Pods again.

    What runs before the nodes waits for Pods: on a single control plane
    node they have nowhere else to run, and the registry they pull from only
    runs on the bootstrap node. A skipped node keeps its cordon, since nothing
    would drain it again.
    """
    template = environment.get_template(str(template_path))
    context = next(iter(render_contexts))
    nodes = context.data["pillar"]["metalk8s"]["nodes"]
    bootstrap = {node for node in nodes if "bootstrap" in nodes[node]["roles"]}
    masters = {node for node in nodes if "master" in nodes[node]["roles"]}
    expected = bootstrap | (masters if len(masters) == 1 else set())

    def uncordoned() -> Dict[str, Dict[str, Any]]:
        states = salt.utils.yaml.safe_load(template.render(**context.data))
        found = [s for s in states if "metalk8s_cordon.node_uncordoned" in states[s]]
        return {args["name"]: args for args in (_state_args(states, s) for s in found)}

    states = uncordoned()
    assert set(states) == expected
    assert all(args["order"] == "first" for args in states.values())

    for node in nodes.values():
        node["version"] = context.data["pillar"]["metalk8s"]["cluster_version"]
        node["version_applied"] = node["version"]
        node["version_in_progress"] = None
    assert not uncordoned(), "uncordons a node the upgrade skips"
