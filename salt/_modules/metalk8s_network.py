"""Metalk8s network related utilities."""

import ipaddress
import itertools
import logging

import psutil  # pylint: disable=3rd-party-module-not-gated

from salt.exceptions import CommandExecutionError
import salt.utils.data

K8S_CLUSTER_ADDRESS_NUMBER = 0
OIDC_ADDRESS_NUMBER = 6
COREDNS_ADDRESS_NUMBER = 9


log = logging.getLogger(__name__)

__virtualname__ = "metalk8s_network"


def __virtual__():
    return __virtualname__


def _pick_nth_service_ip(n):
    """
    Pick the nth IP address from a network range, based on pillar
    configurations provided in CIDR notation.
    """
    cidr = __pillar__.get("networks", {}).get("service")
    if cidr is None:
        raise CommandExecutionError('Pillar key "networks:service" must be set.')

    network = ipaddress.IPv4Network(cidr)
    # NOTE: hosts() method below returns usable hosts in a network.
    # The usable hosts are all the IP addresses that belong to the network,
    # except the network address itself and the network broadcast address.
    ip = next(itertools.islice(network.hosts(), n, None), None)
    if ip is None:
        raise CommandExecutionError(
            f"Could not obtain an IP in the network range {cidr}"
        )
    return str(ip)


def get_kubernetes_service_ip():
    """
    Return the Kubernetes service cluster IP.

    This IP is arbitrarily selected as the first IP from the usable hosts
    range.
    Note:
    In kube-apiserver Pod manifest, we define a service-cluster-ip-range which
    sets the kube-api address to the first usable host.
    """
    return _pick_nth_service_ip(K8S_CLUSTER_ADDRESS_NUMBER)


def get_cluster_dns_ip():
    """
    Return the CoreDNS cluster IP.

    This IP is arbitrarily selected as the tenth IP from the usable hosts
    range.
    """
    return _pick_nth_service_ip(COREDNS_ADDRESS_NUMBER)


def get_oidc_service_ip():
    """
    Return the OIDC service cluster IP.

    This IP is arbitrarily selected as the seventh IP from the usable hosts
    range.
    """
    return _pick_nth_service_ip(OIDC_ADDRESS_NUMBER)


def get_ip_from_cidrs(cidrs, current_ip=None):
    """
    Return the first IP available

    A current_ip can be given so that if the current_ip is already part of
    one cidr we keep this IP (otherwise we return the first one)
    """
    first_ip = None

    for cidr in cidrs:
        ip_addrs = __salt__["network.ip_addrs"](cidr=cidr)
        if current_ip and current_ip in ip_addrs:
            # Current IP still valid, return it
            return current_ip

        if ip_addrs and first_ip is None:
            first_ip = ip_addrs[0]

    if not first_ip:
        raise CommandExecutionError(
            f"Unable to find an IP on this host in one of this cidr: {', '.join(cidrs)}"
        )

    return first_ip


def get_mtu_from_ip(ip):
    """
    Return the MTU of the first interface with the specified IP
    """
    ifaces = __salt__["network.ifacestartswith"](ip)

    if not ifaces:
        raise CommandExecutionError(f'Unable to get interface for "{ip}"')

    iface = ifaces[0]

    if len(ifaces) > 1:
        log.warning(
            'Several interfaces match the IP "%s", %s will be used: %s',
            ip,
            iface,
            ", ".join(ifaces),
        )

    return int(__salt__["file.read"](f"/sys/class/net/{iface}/mtu"))


def _get_iface_from_ip(ip):
    """
    Return the name of the first interface holding the given IP, or None

    The interface is resolved live, on purpose: the `ip_interfaces` grain is
    only computed when the minion daemon starts, which may happen before the
    interface holding the IP exists (bond, VLAN, ...), and grains are not
    refreshed automatically afterwards.
    """
    if not ip:
        return None

    ifaces = __salt__["network.ifacestartswith"](ip)

    if not ifaces:
        log.warning('Unable to get interface for "%s"', ip)
        return None

    iface = ifaces[0]

    if len(ifaces) > 1:
        log.warning(
            'Several interfaces match the IP "%s", %s will be used: %s',
            ip,
            iface,
            ", ".join(ifaces),
        )

    return iface


def get_planes_interfaces():
    """
    Return the IP and the interface holding it for each plane

    .. code-block:: python

        {
            "control_plane": {"ip": "10.200.0.42", "interface": "eth1"},
            "workload_plane": {"ip": "10.100.0.42", "interface": "eth3"},
        }

    An `interface` is None when no interface holds the plane IP, so that
    callers can tell "not resolved" apart from a real interface name.
    """
    metalk8s_grains = __grains__.get("metalk8s") or {}

    result = {}
    for plane in ["control_plane", "workload_plane"]:
        ip = metalk8s_grains.get(f"{plane}_ip")
        result[plane] = {"ip": ip, "interface": _get_iface_from_ip(ip)}

    return result


def get_listening_processes():
    """
    Get all the listening processes on the local node

    Output:
    ```
    {
        '<port>': {
            '<ip>': {
                'pid': <pid>,
                'name': '<process_name>'
            }
        }
    }
    ```
    """
    all_listen_connections = {}
    for sconn in psutil.net_connections("inet"):
        if sconn.status != psutil.CONN_LISTEN:
            continue

        ip, port = sconn.laddr
        # If `<ip>` is `::1` replace with `127.0.0.1` so that we consider only IPv4
        if ip == "::1":
            ip = "127.0.0.1"
        # If `<ip>` is `::` replace with `0.0.0.0` so that we consider only IPv4
        elif ip == "::":
            ip = "0.0.0.0"

        all_listen_connections.setdefault(str(port), {}).update(
            {
                ip: {
                    "pid": sconn.pid,
                    "name": psutil.Process(sconn.pid).name(),
                }
            }
        )

    return all_listen_connections


def routes():
    """
    Return currently configured IPv4 routes from routing table

    CLI Example:

    .. code-block:: bash

        salt '*' metalk8s_network.routes
    """
    ret = []
    cmd = "ip -4 route show table main"
    out = __salt__["cmd.run"](cmd)
    for line in out.splitlines():
        comps = line.split()

        if comps[0] in ("unreachable", "blackhole"):
            continue

        if comps[0] == "default":
            ip_interface = ""
            if comps[3] == "dev":
                ip_interface = comps[4]

            ret.append(
                {
                    "addr_family": "inet",
                    "destination": "0.0.0.0",
                    "gateway": comps[2],
                    "netmask": "0.0.0.0",
                    "flags": "UG",
                    "interface": ip_interface,
                }
            )
        else:
            try:
                address_mask = __salt__["network.convert_cidr"](comps[0])
            except ValueError:
                log.warning("Unsupported route type or format: %s", line)
                continue

            ip_interface = ""
            if comps[1] == "dev":
                ip_interface = comps[2]

            ret.append(
                {
                    "addr_family": "inet",
                    "destination": address_mask["network"],
                    "gateway": "0.0.0.0",
                    "netmask": address_mask["netmask"],
                    "flags": "U",
                    "interface": ip_interface,
                }
            )

    return ret


def _pillar_get(key, default=""):
    # Salt 3008 masks `pillar.get` results outside of template rendering
    # (CLI, salt-api, runners), so read `__pillar__` directly instead.
    return salt.utils.data.traverse_dict_and_list(__pillar__, key, default)


def get_control_plane_ingress_ip():
    return _pillar_get("metalk8s:cluster_config:status:controlPlane:ingress:ip")


def get_control_plane_ingress_endpoint():
    return _pillar_get("metalk8s:cluster_config:status:controlPlane:ingress:endpoint")


def get_portmap_ips(as_cidr=False):
    result = set()
    portmap_cidrs = _pillar_get("networks:portmap:cidr")

    if portmap_cidrs:
        if not isinstance(portmap_cidrs, list):
            portmap_cidrs = [portmap_cidrs]
        if as_cidr:
            result = set(portmap_cidrs)
        else:
            for cidr in portmap_cidrs:
                result.update(__salt__["network.ip_addrs"](cidr=cidr))
    else:
        if as_cidr:
            result = set(_pillar_get("networks:workload_plane:cidr"))
        else:
            result = {__grains__["metalk8s"]["workload_plane_ip"]}

    # Add potentials VIPs configured by the MetalK8s Operator
    vip_pools = _pillar_get("metalk8s:cluster_config:spec:workloadPlane:virtualIPPools")
    if vip_pools:
        for _, pool in vip_pools.items():
            if as_cidr:
                result.update(f"{ip}/32" for ip in pool["addresses"])
            else:
                result.update(pool["addresses"])

    if as_cidr:
        result.add("127.0.0.1/32")
    else:
        result.add("127.0.0.1")

    return sorted(result)


def get_nodeport_cidrs():
    result = set()
    nodeport_cidrs = _pillar_get("networks:nodeport:cidr")

    if nodeport_cidrs:
        if not isinstance(nodeport_cidrs, list):
            nodeport_cidrs = [nodeport_cidrs]
        result = set(nodeport_cidrs)
    else:
        result = set(_pillar_get("networks:workload_plane:cidr"))

    result.add("127.0.0.1/32")

    return sorted(result)


def get_control_plane_ingress_external_ips():
    """Get all Control Plane Ingress external IPs

    NOTE: Only the first one will be used as redirect IP for oidc
    """
    master_nodes = __salt__["metalk8s.minions_by_role"]("master")

    # This function only run on master
    mine_ret = __salt__["saltutil.runner"](
        "mine.get", tgt=",".join(master_nodes), tgt_type="list", fun="control_plane_ip"
    )

    if not isinstance(mine_ret, dict):
        raise CommandExecutionError(
            f"Unable to get master Control Plane IPs: {mine_ret}"
        )

    control_plane_ingress_ip = __salt__[
        "metalk8s_network.get_control_plane_ingress_ip"
    ]()
    mine_control_plane_ips = list(mine_ret.values())
    if control_plane_ingress_ip in mine_control_plane_ips:
        mine_control_plane_ips.remove(control_plane_ingress_ip)

    return [control_plane_ingress_ip] + sorted(mine_control_plane_ips)
