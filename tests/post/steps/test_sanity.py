import json
import shlex

import kubernetes.client
from kubernetes.client.rest import ApiException
import pytest
from pytest_bdd import scenario, then, parsers

from tests import kube_utils
from tests import utils

# Scenarios {{{


@scenario("../features/sanity.feature", "List Pods")
def test_list_pods(host):
    pass


@scenario("../features/sanity.feature", "Exec in Pods")
def test_exec_in_pods(host):
    pass


@scenario("../features/sanity.feature", "Read Pod logs")
def test_read_pod_logs(host):
    pass


@scenario("../features/sanity.feature", "Static Pod runs where expected")
def test_static_pod_running(host):
    pass


@scenario("../features/sanity.feature", "Deployment has available replicas")
def test_deployment_running(host):
    pass


@scenario("../features/sanity.feature", "DaemonSet has desired Pods ready")
def test_daemonset_running(host):
    pass


@scenario("../features/sanity.feature", "Registry is Ready")
def test_registry_ready(host):
    pass


@scenario("../features/sanity.feature", "The registry serves the MetalK8s archive")
def test_metalk8s_archive_served(host):
    pass


@scenario(
    "../features/sanity.feature",
    "The MetalK8s ISO is mounted from the registry archives",
)
def test_metalk8s_iso_mounted(host):
    pass


@scenario(
    "../features/sanity.feature", "No container uses the legacy MetalK8s registry"
)
def test_no_legacy_registry(host):
    pass


@scenario("../features/sanity.feature", "Package is installed on every node")
def test_package_installed(host):
    pass


@scenario(
    "../features/sanity.feature", "Systemd unit is enabled and running on every node"
)
def test_systemd_unit_running(host):
    pass


@scenario(
    "../features/sanity.feature", "The worker image cache is filled on every node"
)
def test_worker_image_cache_filled(host):
    pass


@scenario(
    "../features/sanity.feature",
    "Every node is synced to the image caches of its roles",
)
def test_image_caches_synced(host):
    pass


@scenario("../features/sanity.feature", "StatefulSet has available replicas")
def test_statefulset_running(host):
    pass


@scenario(
    "../features/sanity.feature",
    "Dex has available replicas",
)
def test_dex_deploy(host):
    pass


@scenario(
    "../features/sanity.feature",
    "Fluent-bit has available replicas",
)
def test_fluent_bit_ds(host):
    pass


@scenario(
    "../features/sanity.feature",
    "Loki has available replicas",
)
def test_loki_sts(host):
    pass


# }}}
# Then {{{


@then(
    parsers.parse(
        "we can exec '{command}' in a pod labeled '{label}' "
        "in the '{namespace}' namespace"
    )
)
def check_exec(host, k8s_client, command, label, namespace):
    def _wait_for_pod():
        pods = kube_utils.get_pods(k8s_client, label=label, namespace=namespace)
        assert len(pods) > 0
        return pods[0]

    pod = utils.retry(
        _wait_for_pod, times=10, wait=3, name="wait for pod labeled '{}'".format(label)
    )

    with host.sudo():
        host.check_output(
            "kubectl --kubeconfig=/etc/kubernetes/admin.conf "
            "exec --namespace %s %s -- %s",
            namespace,
            pod.metadata.name,
            command,
        )


@then(
    parsers.parse(
        "we can read logs from all containers in a pod labeled '{label}' "
        "in the '{namespace}' namespace"
    )
)
def read_pod_logs(k8s_client, label, namespace):
    def _wait_for_pod():
        pods = kube_utils.get_pods(k8s_client, label=label, namespace=namespace)
        assert len(pods) > 0
        return pods[0]

    pod = utils.retry(
        _wait_for_pod, times=10, wait=3, name="wait for pod labeled '{}'".format(label)
    )

    # NOTE: We use Kubernetes client instead of DynamicClient as it
    # ease the retrieving of Pod logs
    client = kubernetes.client.CoreV1Api(api_client=k8s_client.client)

    for container in pod.spec.containers:
        logs = client.read_namespaced_pod_log(
            pod.metadata.name, namespace, container=container.name
        )

        assert logs.strip(), (
            "Couldn't find logs for container '{}' in Pod '{}' (status {})"
        ).format(container.name, pod.metadata.name, pod.status.phase)


@then(
    parsers.parse(
        "the static Pod '{name}' in the '{namespace}' namespace runs on '{role}' nodes"
    )
)
def check_static_pod(k8s_client, name, namespace, role):
    node_k8s_client = k8s_client.resources.get(api_version="v1", kind="Node")
    if role == "all":
        nodes = node_k8s_client.get()
    else:
        role_label = "node-role.kubernetes.io/{}=".format(role)
        nodes = node_k8s_client.get(label_selector=role_label)

    pod_names = ["{}-{}".format(name, node.metadata.name) for node in nodes.items]
    for pod_name in pod_names:
        utils.retry(
            kube_utils.check_pod_status(
                k8s_client,
                pod_name,
                namespace=namespace,
                state="Running",
            ),
            times=10,
            wait=3,
            name="wait for static Pod '{}/{}'".format(namespace, pod_name),
        )


@then(
    parsers.parse(
        "the Deployment '{name}' in the '{namespace}' namespace has all desired "
        "replicas available"
    )
)
def check_deployment(k8s_client, name, namespace):
    def _wait_for_deployment():
        try:
            deploy = k8s_client.resources.get(
                api_version="apps/v1", kind="Deployment"
            ).get(name=name, namespace=namespace)
        except ApiException as exc:
            if exc.status == 404:
                pytest.fail("Deployment '{}/{}' does not exist".format(namespace, name))
            raise

        assert deploy.spec.replicas == deploy.status.availableReplicas, (
            "Deployment is not ready yet (desired={desired}, "
            "available={status.available_replicas}, "
            "unavailable={status.unavailable_replicas})"
        ).format(desired=deploy.spec.replicas, status=deploy.status)

    utils.retry(
        _wait_for_deployment,
        times=10,
        wait=3,
        name="wait for Deployment '{}/{}'".format(namespace, name),
    )


@then(
    parsers.parse(
        "the StatefulSet '{name}' in the '{namespace}' namespace has all desired "
        "replicas available"
    )
)
def check_statefulset(k8s_client, name, namespace):
    def _wait_for_stateful_set():
        try:
            stateful_set = k8s_client.resources.get(
                api_version="apps/v1", kind="StatefulSet"
            ).get(name=name, namespace=namespace)
        except ApiException as exc:
            if exc.status == 404:
                pytest.fail(
                    "StatefulSet '{}/{}' does not exist".format(namespace, name)
                )
            raise

        desired = stateful_set.spec.replicas
        ready = stateful_set.status.readyReplicas
        assert desired == ready, (
            "StatefulSet is not ready yet (desired={}, ready={})"
        ).format(desired, ready)

    utils.retry(
        _wait_for_stateful_set,
        times=10,
        wait=3,
        name="wait for StatefulSet '{}/{}'".format(namespace, name),
    )


@then(parsers.parse("the Registry '{name}' is Ready"))
def check_registry_ready(k8s_client, name):
    def _wait_for_registry():
        try:
            registry = k8s_client.resources.get(
                api_version="metalk8s.scality.com/v1alpha1", kind="Registry"
            ).get(name=name)
        except ApiException as exc:
            if exc.status == 404:
                pytest.fail(f"Registry '{name}' does not exist")
            raise

        for cond in registry.status.conditions or []:
            if cond.type == "Ready":
                assert (
                    cond.status == "True"
                ), f"Registry '{name}' is not Ready yet: {cond.message}"
                return

        raise AssertionError(f"Registry '{name}' has no Ready condition yet")

    utils.retry(
        _wait_for_registry,
        times=10,
        wait=3,
        name=f"wait for Registry '{name}'",
    )


@then("the SolutionArchive of this MetalK8s version is replicated")
def check_metalk8s_archive_replicated(k8s_client, version):
    name = f"metalk8s-{version}"

    def _check_replicated():
        try:
            archive = k8s_client.resources.get(
                api_version="metalk8s.scality.com/v1alpha1", kind="SolutionArchive"
            ).get(name=name)
        except ApiException as exc:
            if exc.status == 404:
                pytest.fail(f"SolutionArchive '{name}' does not exist")
            raise

        status = archive.to_dict().get("status") or {}
        assert (
            status.get("replicated") is True
        ), f"SolutionArchive '{name}' is not replicated yet: {status}"

    utils.retry(
        _check_replicated, times=10, wait=6, name=f"wait for '{name}' replicated"
    )


@then("the MetalK8s ISO is mounted from the registry archives only")
def check_metalk8s_iso_mounted(host, version):
    mountpoint = f"/srv/scality/metalk8s/solutions/metalk8s/{version}"
    archive = f"/srv/scality/metalk8s/archives/metalk8s-{version}.iso"
    # ISOs older than 136.0 keep their legacy mount until they are removed
    legacy = f"/srv/scality/metalk8s-{version}"

    with host.sudo():
        targets = host.check_output("findmnt --raw --noheadings --output TARGET")
        assert (
            legacy not in targets.splitlines()
        ), f"the ISO is still mounted at '{legacy}'"

        result = host.run(
            "findmnt --noheadings --output MAJ:MIN --mountpoint %s", mountpoint
        )
        assert result.rc == 0, f"nothing is mounted at '{mountpoint}'"

        # Salt mounts the copy at bootstrap and the agent adopts that mount,
        # since it sees its archives at their host path. After a reboot the
        # agent mounts it from a device node in its container, which the host
        # cannot open: read the backing file from sysfs.
        backing_file = host.check_output(
            "cat /sys/dev/block/%s/loop/backing_file", result.stdout.strip()
        )
    assert (
        backing_file == archive
    ), f"'{mountpoint}' is backed by '{backing_file}', not by '{archive}'"


# Prefix of the images served by the nginx `repositories` Pod for the MetalK8s ISO
# itself, Solutions have their own `<registry>/<solution>-<version>/`.
LEGACY_METALK8S_IMAGE_PREFIX = "metalk8s-registry-from-config.invalid/metalk8s-"

IMAGE_PULL_FAILURES = {"ErrImagePull", "ImagePullBackOff", "InvalidImageName"}


def _all_pods(k8s_client):
    return k8s_client.resources.get(api_version="v1", kind="Pod").get().items


@then("no container references the legacy MetalK8s registry")
def check_no_legacy_registry(k8s_client):
    legacy = sorted(
        f"{pod.metadata.namespace}/{pod.metadata.name}: {container.image}"
        for pod in _all_pods(k8s_client)
        for container in [
            *(pod.spec.initContainers or []),
            *(pod.spec.containers or []),
        ]
        if container.image.startswith(LEGACY_METALK8S_IMAGE_PREFIX)
    )
    assert not legacy, "legacy MetalK8s images:\n" + "\n".join(legacy)


@then("no container fails to pull its image")
def check_no_image_pull_failure(k8s_client):
    def _check_pulls():
        failing = sorted(
            f"{pod.metadata.namespace}/{pod.metadata.name}: {status.image} "
            f"({status.state.waiting.reason})"
            for pod in _all_pods(k8s_client)
            for status in [
                *(pod.status.initContainerStatuses or []),
                *(pod.status.containerStatuses or []),
            ]
            if status.state.waiting
            and status.state.waiting.reason in IMAGE_PULL_FAILURES
        )
        assert not failing, "image pull failures:\n" + "\n".join(failing)

    utils.retry(_check_pulls, times=6, wait=10, name="check image pulls")


@then(parsers.parse("the package '{name}' is installed on every node"))
def check_package_installed(host, ssh_config, k8s_client, name):
    def _check_package():
        versions = _salt_on_every_node(
            host, ssh_config, k8s_client, "pkg.version", name
        )

        # An absent package answers with an empty string, and a minion that failed
        # to run the function answers with its error message, so only take a version
        # number for an answer, and quote what came back instead.
        missing = {
            node: version
            for node, version in versions.items()
            if not isinstance(version, str) or not version[:1].isdigit()
        }
        answers = ", ".join(
            f"{node} ({version!r})" for node, version in sorted(missing.items())
        )
        assert not missing, f"'{name}' is not installed on {answers}"

    utils.retry(_check_package, times=3, wait=5, name=f"check package '{name}'")


@then(parsers.parse("the systemd unit '{name}' is enabled and running on every node"))
def check_systemd_unit_running(host, ssh_config, k8s_client, name):
    def _check_unit():
        for description, function in [
            ("enabled", "service.enabled"),
            ("running", "service.status"),
        ]:
            results = _salt_on_every_node(host, ssh_config, k8s_client, function, name)

            failed = sorted(
                node for node, result in results.items() if result is not True
            )
            assert not failed, f"'{name}' is not {description} on {', '.join(failed)}"

    utils.retry(_check_unit, times=3, wait=5, name=f"check systemd unit '{name}'")


@then(parsers.parse("every node holds the worker image cache in '{directory}'"))
def check_worker_image_cache(host, ssh_config, k8s_client, version, directory):
    """Check every node holds the worker boot cache of this version.

    The bootstrap node reads it from the ISO, a joining node pulls it from
    the registry. Both write the same directory, named after the ImageCache
    resource, with the sentinel `imagecachectl` writes last.
    """
    sentinel = f"{directory}/worker-{version.replace('.', '-')}/.image-cache-agent.json"

    def _check_sentinel():
        results = _salt_on_every_node(
            host, ssh_config, k8s_client, "file.file_exists", sentinel
        )

        missing = sorted(node for node, found in results.items() if found is not True)
        assert not missing, f"no '{sentinel}' on {', '.join(missing)}"

    utils.retry(_check_sentinel, times=3, wait=5, name=f"check '{sentinel}'")


# The role label each boot cache variant selects, `None` for every node.
IMAGE_CACHE_ROLES = {
    "worker": None,
    "control-plane": "node-role.kubernetes.io/master",
    "etcd": "node-role.kubernetes.io/etcd",
    "registry": "node-role.kubernetes.io/registry",
    "bootstrap": "node-role.kubernetes.io/bootstrap",
}


@then("every node is synced to the image caches of its roles")
def check_image_caches_synced(k8s_client, version):
    """Check the agent reports each ImageCache of this version synced.

    The agent labels each node it selects with the status of each resource.
    """
    suffix = version.replace(".", "-")

    def _check_labels():
        nodes = k8s_client.resources.get(api_version="v1", kind="Node").get().items
        assert nodes, "no Kubernetes node to check"

        not_synced = []
        for node in nodes:
            labels = node.to_dict()["metadata"].get("labels") or {}
            for variant, role in IMAGE_CACHE_ROLES.items():
                if role is not None and role not in labels:
                    continue
                key = f"image-cache.scality.com/{variant}-{suffix}"
                if labels.get(key) != "synced":
                    not_synced.append(f"{node.metadata.name} ({key}={labels.get(key)})")

        assert not not_synced, f"not synced: {', '.join(not_synced)}"

    utils.retry(_check_labels, times=30, wait=10, name="check image cache labels")


def _salt_on_every_node(host, ssh_config, k8s_client, function, *args):
    """Run a Salt execution function on every node, return the result per node.

    Target the Kubernetes nodes by name rather than every minion, so that a node
    staying silent fails the check instead of dropping out of the results.
    """
    nodes = sorted(
        node.metadata.name
        for node in k8s_client.resources.get(api_version="v1", kind="Node").get().items
    )
    assert nodes, "no Kubernetes node to check"

    # Quoted: the command is joined into one shell line before it runs, so an
    # argument could otherwise be split or glob expanded on the way.
    command = [
        "salt",
        "--static",
        "--out=json",
        "-L",
        ",".join(nodes),
        function,
        *(shlex.quote(arg) for arg in args),
    ]
    results = json.loads(utils.run_salt_command(host, command, ssh_config).stdout)

    silent = sorted(set(nodes) - set(results))
    assert not silent, f"no answer from {', '.join(silent)}"

    return results


# }}}
