"""
Various functions to interact with :program:`containerd` using :command:`ctr`.
"""

import logging

log = logging.getLogger(__name__)


__virtualname__ = "containerd"


def __virtual__():
    return __virtualname__


def load_cri_image(path, fullname=None):
    """
    Load a Docker image archive into the :program:`containerd` CRI image cache.

    .. note::

       This uses the :command:`ctr` command.

    path
        Path of the Docker image archive to load
    """
    log.info('Importing image from "%s" into CRI cache', path)
    # NOTE: `--local` keeps the import out of the transfer service, which
    # labels each name read from the archive with `gc.bref.image=<index name>`
    # and `gc.expire`: when that name is the index name, the image refers to
    # itself, already expired, and the next GC deletes it.
    cmd = 'ctr --debug -n k8s.io image import --local --platform "linux/amd64"'
    if fullname:
        cmd += f' --index-name "{fullname}"'

    # NOTE: Path has to be the last argument
    cmd += f' "{path}"'

    return __salt__["cmd.run_all"](cmd)
