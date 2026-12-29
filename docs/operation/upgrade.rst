Cluster Upgrade
===============

MetalK8s clusters are upgraded using the utility scripts packaged with
every new release.
This topic describes upgrading MetalK8s and all components included
in the stack.

Supported Versions
******************

.. note::

    MetalK8s supports upgrade of *at most* one major version at a time.
    For example:

    - from 123.1.2 to 124.2.0,
    - from 123.0.1 to 124.0.0.

    Refer to the
    `release notes <https://github.com/scality/metalk8s/releases>`_ for more
    information.

Prerequisites
*************

ISO Preparation
---------------

Provision a new MetalK8s ISO by running the utility script shipped
with the current installation.

.. parsed-literal::

   /srv/scality/metalk8s-X.X.X/iso-manager.sh -a <path_to_iso>

Pre-Checks
----------

Use the ``--dry-run`` option to validate your environment for upgrade:

.. code::

   /srv/scality/metalk8s-X.Y.Z/upgrade.sh --dry-run --verbose

This will simulate the upgrade pre-checks and provide an overview of
the changes to be carried out in your MetalK8s cluster.

.. important::

    The version prefix metalk8s-**X.Y.Z** must be the *new* MetalK8s version
    you want to upgrade to.

Upgrade
*******

#. Run the utility script shipped with the *new* version you want to
   upgrade to.

#. From the :term:`Bootstrap node`, launch the upgrade.

   .. code::

      /srv/scality/metalk8s-X.Y.Z/upgrade.sh

   .. important::

      The version prefix metalk8s-**X.Y.Z** must be the *new* MetalK8s version
      you want to upgrade to.

Upgrading from 134.0
********************

In |version|, a registry in the cluster serves the MetalK8s container
images. 134.0 runs no such registry: the upgrade from 134.0 brings it up
before it upgrades etcd, the API servers and the nodes.

#. From the :term:`Bootstrap node`, add the new ISO with the script of 134.0,
   which mounts it at ``/srv/scality/metalk8s-``\ |version|:

   .. parsed-literal::

      /srv/scality/metalk8s-134.0.X/iso-manager.sh -a <path_to_iso>

#. Check the environment, then launch the upgrade, from that mount:

   .. parsed-literal::

      /srv/scality/metalk8s-|version|/upgrade.sh --dry-run --verbose
      /srv/scality/metalk8s-|version|/upgrade.sh

Disk space
----------

The upgrade copies the new ISO to ``/srv/scality/metalk8s/archives/`` on the
Bootstrap node. Every node also stores the images it starts from, before the
registry serves anything, under ``/var/lib/image-cache``: about 1.5 GB on a
control plane node that also runs etcd, and 850 MB on a worker node. The
download needs up to 850 MB more, in ``/var/lib/metalk8s``.

The pre-checks refuse to start if a node lacks room for these. They do not
count the space containerd needs to import the images, in
``/var/lib/containerd``.

What the upgrade does
---------------------

- The Bootstrap node takes the images it starts from out of the ISO, and
  mounts the ISO again at
  ``/srv/scality/metalk8s/solutions/metalk8s/``\ |version|, where the
  registry serves it from.
- Every other node downloads, from the Bootstrap node, the images it starts
  from, then the registry comes up. Until a node is upgraded, its Pods keep
  pulling the 134.0 images from the Bootstrap node.
- Last, ``upgrade.sh`` removes the mount at
  ``/srv/scality/metalk8s-``\ |version| it ran from. A failed upgrade keeps
  that mount: run ``upgrade.sh`` from it again to resume.

Keep the 134.0 ISO file where it is until every node runs |version|: the
nodes not upgraded yet pull their images from it.

After the upgrade
-----------------

The scripts of |version| are in
``/srv/scality/metalk8s/solutions/metalk8s/``\ |version|. The 134.0 ISO stays
mounted where it was. Once every node runs |version|, remove it:

.. parsed-literal::

   /srv/scality/metalk8s/solutions/metalk8s/|version|/iso-manager.sh -r <path_to_134.0_iso>

Resuming an Interrupted Upgrade
*******************************

Nodes are upgraded one at a time, and each one carries the
``metalk8s.scality.com/version-in-progress`` annotation for as long as its
deployment runs. A node that fails mid-upgrade keeps that annotation, and
the last version it completed stays recorded in
``metalk8s.scality.com/version-applied``. Both are maintained by the node
deployment itself, so they also follow a node added through
:doc:`/installation/expansion`.

To resume, run ``upgrade.sh`` again with the same version. Only the nodes
that need it are deployed again: those still carrying the in-progress
annotation, and those that never recorded the destination version. A node
whose ``metalk8s.scality.com/version-applied`` already reads the destination
is left alone. For as long as a node carries the in-progress annotation, the
upgrade prechecks refuse any other destination, since moving that node to
another version would mean downgrading it.

.. important::

   Do not point ``upgrade.sh`` at a version older than the one the cluster
   runs. A node that completed a newer version is skipped, not moved back.
   Use ``downgrade.sh`` to go back to an older version, as described in
   :doc:`/operation/downgrade`.
