"""Store how a host reaches the cluster registry in pillar.

A joining node fills its image cache before it runs kube-proxy or resolves
cluster names, so it reaches the registry servers on their node addresses, and
trusts the CA of their certificates.
"""

import os.path

from salt.exceptions import CommandExecutionError

__virtualname__ = "metalk8s_registry"

NAMESPACE = "metalk8s-registry"
# The static-oci-registry Pods run in the host network, so the endpoints of
# their Service are node addresses. Only the Ready ones are listed, unlike the
# nodes the Registry selects, which include a registry node not serving yet.
SERVER_SERVICE = "metalk8s-registry-server"
# The registry operator publishes the CA with the containerd mirror
# configuration of every node.
MIRROR_CONFIGMAP = "metalk8s-registry-containerd-mirror"


def __virtual__():
    if "metalk8s_kubernetes.get_object" not in __salt__:
        return False, "Missing metalk8s_kubernetes module"
    return __virtualname__


def _ca(kubeconfig):
    mirror = __salt__["metalk8s_kubernetes.get_object"](
        kind="ConfigMap",
        apiVersion="v1",
        name=MIRROR_CONFIGMAP,
        namespace=NAMESPACE,
        kubeconfig=kubeconfig,
    )
    ca = ((mirror or {}).get("data") or {}).get("ca.crt")
    if not ca:
        raise CommandExecutionError(
            f"No registry CA in ConfigMap {MIRROR_CONFIGMAP} "
            f"in namespace {NAMESPACE}"
        )
    return ca


def ext_pillar(minion_id, pillar, kubeconfig):  # pylint: disable=unused-argument
    registry = {}
    errors = []

    if not os.path.isfile(kubeconfig):
        errors.append(f"{__virtualname__}: kubeconfig not found at {kubeconfig}")
    else:
        try:
            registry["endpoints"] = __salt__[
                "metalk8s_kubernetes.get_service_endpoints"
            ](SERVER_SERVICE, NAMESPACE, kubeconfig=kubeconfig)
        except CommandExecutionError as exc:
            errors.append(str(exc))

        try:
            registry["ca"] = _ca(kubeconfig)
        except CommandExecutionError as exc:
            errors.append(str(exc))

    if errors:
        registry.update(__utils__["pillar_utils.errors_to_dict"](errors))

    result = {"metalk8s": {"registry": registry}}

    __utils__["pillar_utils.promote_errors"](result["metalk8s"], "registry")

    return result
