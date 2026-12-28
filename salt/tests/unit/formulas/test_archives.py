"""Tests for the mounts of the MetalK8s archives.

134.0 mounted every ISO at `/srv/scality/metalk8s-<version>`, with an fstab
entry, the 136.0 ISO it was upgraded to included. Once that upgrade completed,
the registry node agent serves this ISO from its own mount: the old one goes.
"""

import re
from pathlib import Path
from typing import Any, Dict, Iterable
from unittest.mock import MagicMock

import jinja2
import pytest
import salt.utils.yaml  # type: ignore

from tests.unit.formulas.fixtures import salt as salt_fixtures
from tests.unit.formulas.fixtures.context import Context
from tests.unit.formulas.fixtures.rendered import RenderedStates, required_states

LEGACY_MOUNTS_ABSENT = Path("metalk8s/archives/legacy-mounts-absent.sls")
NOTHING_STATE = "No legacy mount to remove"


def _state_args(states: Dict[str, Any], state_id: str) -> Dict[str, Any]:
    """Return the arguments of a single-function state as one mapping."""
    (body,) = states[state_id].values()
    return {key: value for arg in body for key, value in arg.items()}


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [LEGACY_MOUNTS_ABSENT], indirect=True)
def test_only_the_old_mount_of_a_served_iso_goes(
    rendered_states: RenderedStates,
) -> None:
    """Check the old mount of an ISO the registry serves goes, for good.

    The fstab entry first, so that a reboot does not bring it back. Lazily:
    `upgrade.sh` runs from it. A legacy ISO keeps its mount, for its saltenv
    and nginx, and a directory archive has none.
    """
    checked = False

    for case_id, states in rendered_states:
        if "Without any archives" in case_id:
            assert NOTHING_STATE in states, case_id
            continue

        # Only the first archive of each case is an ISO the registry serves.
        mounts = [s for s in states if s.startswith("Unmount '")]
        assert len(mounts) == 1, f"unmounts {mounts} ({case_id})"
        (unmount,) = mounts
        path = unmount.split("'")[1]
        assert re.fullmatch(r"/srv/scality/metalk8s-\d+\.\d+\.\d+", path), case_id
        fstab = f"Remove the fstab entry of '{path}'"
        rmdir = f"Remove the mount point '{path}'"

        args = _state_args(states, fstab)
        assert args["fs_file"] == path, case_id
        assert args["name"].endswith(".iso"), case_id

        args = _state_args(states, unmount)
        assert args["name"] == f"umount --lazy '{path}'", case_id
        assert args["onlyif"] == f"mountpoint -q '{path}'", case_id
        assert fstab in required_states(states, unmount), case_id

        # Removes the directory only if empty, should the unmount have failed.
        assert _state_args(states, rmdir)["name"] == f"rmdir '{path}'", case_id
        assert unmount in required_states(states, rmdir), case_id
        checked = True

    assert checked, "no rendering case removes a mount"


@pytest.mark.formulas
@pytest.mark.parametrize("template_path", [LEGACY_MOUNTS_ABSENT], indirect=True)
def test_the_old_fstab_entry_is_matched_by_its_own_device(
    environment: jinja2.Environment,
    render_contexts: Iterable[Context],
    template_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Check the device is the one `/etc/fstab` holds.

    134.0 mounted the ISO of the bootstrap configuration, while an imported ISO
    is listed as its copy. Salt matches the device too, and reports a success
    when it removes nothing.
    """
    device = "/home/user/metalk8s.iso"
    context = next(iter(render_contexts))
    (archive,) = context.data["salt"].metalk8s.get_archives().values()
    path = f"/srv/scality/metalk8s-{archive['version']}"
    fstab = MagicMock(return_value={path: {"device": device}})
    monkeypatch.setattr(
        salt_fixtures.MODULE_MOCKS["mount"], "fstab", property(lambda _: fstab)
    )

    template = environment.get_template(str(template_path))
    states = salt.utils.yaml.safe_load(template.render(**context.data))
    args = _state_args(states, f"Remove the fstab entry of '{path}'")
    assert args == {"name": device, "fs_file": path}
