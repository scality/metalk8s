"""
States to fill the local container image cache with `imagecachectl`.

`imagecachectl` comes from the image-cache project. It writes the archives a
boot cache image carries under `<cache-path>/<name>/`, next to a sentinel, and
does nothing when that sentinel is already there.
"""

import logging

from salt.exceptions import CommandExecutionError

log = logging.getLogger(__name__)

__virtualname__ = "metalk8s_image_cache"

# What `imagecachectl import` prints when the cache already holds the resource.
_ALREADY_HELD = "already holds"


def __virtual__():
    # No check on the binary here: it may be installed by the same run that
    # applies this state, after the state modules are loaded.
    return __virtualname__


def imported(name, source, cache_path=None, ca_file=None, mirror=None, timeout=None):
    """
    Import a boot cache image into the cache with `imagecachectl import`.

    name
        Name of the cache resource, such as `worker-134-0-0-dev`
    source
        Path of a docker archive, or the upstream reference of an image to pull
    cache_path
        Root of the image cache, the `imagecachectl` default if not set
    ca_file
        CA bundle to verify the registry certificates with
    mirror
        Registry, as `host[:port]`, to pull the source from before the one it
        names. A list is tried in order, until one import succeeds: one
        registry node each, so that a node down does not stop the import.
    timeout
        Seconds each attempt may take, no limit if not set. Set it for a pull:
        a registry that accepts the connection and then stops answering would
        otherwise hold the state forever.
    """
    ret = {"name": name, "result": False, "changes": {}, "comment": ""}
    if not source:
        ret["comment"] = "No source to import from"
        return ret

    flags = []
    if cache_path:
        flags.extend(["--cache-path", cache_path])
    if ca_file:
        flags.extend(["--ca-file", ca_file])
    # One attempt per mirror, in order: unlike the flags above, which every
    # attempt shares, `--mirror` changes from one attempt to the next.
    mirrors = [mirror] if isinstance(mirror, str) else list(mirror or [None])
    commands = [
        [
            "imagecachectl",
            "import",
            "--name",
            name,
            *flags,
            *(["--mirror", entry] if entry else []),
            source,
        ]
        for entry in mirrors
    ]

    if __opts__["test"]:
        ret["result"] = None
        ret["comment"] = "Would run, until one succeeds:\n" + "\n".join(
            " ".join(command) for command in commands
        )
        return ret

    errors = []
    for entry, command in zip(mirrors, commands):
        origin = entry or source
        try:
            out = __salt__["cmd.run_all"](command, python_shell=False, timeout=timeout)
        except CommandExecutionError as exc:
            # Raised when the command cannot start at all, e.g. a missing
            # binary: another mirror would not help.
            ret["comment"] = f"Failed to run imagecachectl: {exc}"
            return ret

        if out["retcode"] != 0:
            # Salt reports a timeout on stdout, the command its own errors on
            # stderr: keep both.
            output = "\n".join(
                text for text in (out["stderr"].strip(), out["stdout"].strip()) if text
            )
            log.warning('Failed to import "%s" from "%s": %s', name, origin, output)
            errors.append(
                f"{origin}: imagecachectl exited with code {out['retcode']}: {output}"
            )
            continue

        ret["result"] = True
        ret["comment"] = "\n".join(errors + [out["stdout"].strip()])
        if _ALREADY_HELD not in out["stdout"]:
            ret["changes"] = {"imported": source}
            if entry:
                ret["changes"]["mirror"] = entry
        return ret

    # The comment reaches the state output, the log reaches the minion log,
    # which is where a failed deployment gets read from.
    log.error('Failed to import "%s" from every mirror', name)
    ret["comment"] = "\n".join(errors)
    return ret
