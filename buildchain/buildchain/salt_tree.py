# coding: utf-8


"""Tasks to deploy the Salt tree on the ISO.

This module copies entire file tree from the repository into the ISO's tree.
Some file are generated on the fly (container images, template files, …).

Overview:

                  ┌─────────────────┐
             ╱───>│render templates │
┌──────────┐╱     └─────────────────┘
│ deploy   │
│ pillar/* │╲     ┌─────────────────┐
└──────────┘ ╲───>│  copy files     │
                  └─────────────────┘

                  ┌─────────────────┐
             ╱───>│render templates │
┌──────────┐╱     └─────────────────┘
│  deploy  │
│  salt/*  │╲     ┌─────────────────┐
└──────────┘ ╲───>│  copy files     │
                  └─────────────────┘
"""

import abc
import importlib
import urllib.request
from pathlib import Path
import sys
from typing import Any, Dict, Iterator, Tuple, Union

from buildchain import builder
from buildchain import config
from buildchain import constants
from buildchain import docker_command
from buildchain import targets
from buildchain import types
from buildchain import utils
from buildchain import versions

sys.path.append(str(constants.STATIC_CONTAINER_REGISTRY))
container_registry: Any = importlib.import_module("static-container-registry")


def task_salt_tree() -> types.TaskDict:
    """Deploy the Salt tree in ISO_ROOT."""
    return {
        "actions": None,
        "task_dep": [
            "_deploy_salt_tree",
        ],
    }


def task__deploy_salt_tree() -> Iterator[types.TaskDict]:
    """Deploy a Salt sub-tree"""
    for file_tree in FILE_TREES:
        yield from file_tree.execution_plan


class _StaticContainerRegistryBase(targets.AtomicTarget, abc.ABC):
    """Common code to interact with `static-container-registry`."""

    def __init__(self, destination: Path, **kwargs: Any):
        """Set target destination.

        Arguments:
            destination: path to the nginx configuration file to write

        Keyword Arguments:
            They are passed to `Target` init method.
        """
        kwargs["targets"] = [destination]
        super().__init__(task_name=destination.name, **kwargs)

    @property
    def task(self) -> types.TaskDict:
        task = self.basic_task
        doc = " ".join(self.__doc__.split()) if self.__doc__ else None
        task.update(
            {
                "title": utils.title_with_target1("NGINX_CFG"),
                "doc": doc,
                "actions": [self._run],
            }
        )
        return task

    def _run(self) -> None:
        """Generate the nginx configuration."""
        parts = self._get_parts()
        with Path(self.targets[0]).open("w", encoding="utf-8") as fp:
            for part in parts:
                fp.write(part)

    @abc.abstractmethod
    def _get_parts(self) -> Iterator[str]:
        """Yield all parts that should go in the generated configuration file."""
        raise NotImplementedError


class CommonStaticContainerRegistry(_StaticContainerRegistryBase):
    """Generate a nginx configuration to serve common static container registry."""

    def _get_parts(self) -> Iterator[str]:
        parts: Iterator[str] = container_registry.create_config(
            None,
            None,
            None,
            with_constants=True,
            only_constants=True,
        )
        return parts


class StaticContainerRegistry(_StaticContainerRegistryBase):
    """Generate a nginx configuration to serve a static container registry."""

    def __init__(
        self,
        root: Path,
        server_root: str,
        name_prefix: str,
        destination: Path,
        **kwargs: Any,
    ):
        """Configure the static-container-registry script.

        Arguments:
            root:        path to the image files
            server_root: where the image files will be stored on the web server
            context:     will prefix every container name
            destination: path to the nginx configuration file to write

        Keyword Arguments:
            They are passed to `Target` init method.
        """
        super().__init__(destination=destination, **kwargs)
        self._img_root = root
        self._srv_root = server_root
        self._name_pfx = name_prefix

    def _get_parts(self) -> Iterator[str]:
        """Yield all parts that should go in the generated configuration file."""
        parts: Iterator[str] = container_registry.create_config(
            self._img_root,
            self._srv_root,
            self._name_pfx,
            with_constants=False,
        )
        return parts


class AlertingRulesManifest(targets.AtomicTarget):
    """Generate a PrometheusRule YAML manifest using the `lib_alert_tree` CLI."""

    def __init__(self, destination: Path, **kwargs: Any):
        kwargs.setdefault("task_dep", []).extend(
            [f"_build_builder:{builder.ALERT_TREE_BUILDER.name}"]
        )
        kwargs.setdefault("file_dep", []).extend(constants.ALERT_TREE_SOURCES)
        super().__init__(targets=[destination], **kwargs)

    @property
    def task(self) -> types.TaskDict:
        task = self.basic_task
        doc = " ".join(self.__doc__.split()) if self.__doc__ else None

        cmd = ["poetry", "run", "python", "-m", "metalk8s"]
        cmd.extend(["gen-rule", "-o", f"/out/{self.targets[0].name}"])
        cmd.extend(["--namespace", "metalk8s-monitoring"])

        task.update(
            {
                "title": utils.title_with_target1("ALERT_TREE"),
                "doc": doc,
                "actions": [
                    docker_command.DockerRun(
                        builder=builder.ALERT_TREE_BUILDER,
                        command=cmd,
                        mounts=[
                            utils.bind_ro_mount(
                                target=Path("/project"),
                                source=constants.LIB_ALERT_TREE_ROOT,
                            ),
                            utils.bind_mount(
                                target=Path("/out"), source=self.targets[0].parent
                            ),
                        ],
                        run_config={"remove": True},
                    )
                ],
            }
        )
        return task


def _download_ui_operator_crds() -> str:
    """Download UI Operator CRDs from GitHub releases."""
    url = (
        f"https://github.com/scality/ui-operator/releases/download/"
        f"{versions.UI_OPERATOR_VERSION}/ui-operator-crds-"
        f"{versions.UI_OPERATOR_VERSION}.yaml"
    )

    try:
        with urllib.request.urlopen(url) as response:
            return str(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise RuntimeError(
                f"Failed to download UI Operator CRDs: File not found at {url}\n"
                f"Please ensure that UI Operator version {versions.UI_OPERATOR_VERSION}"
                f" has been released and the CRDs file is available."
            ) from error
        raise RuntimeError(
            f"Failed to download UI Operator CRDs from {url}: HTTP {error.code}"
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(
            f"Failed to download UI Operator CRDs from {url}: {error.reason}"
        ) from error


PILLAR_FILES: Tuple[Union[Path, targets.AtomicTarget], ...] = (
    Path("pillar/metalk8s/roles/bootstrap.sls"),
    Path("pillar/metalk8s/roles/ca.sls"),
    Path("pillar/metalk8s/roles/etcd.sls"),
    Path("pillar/metalk8s/roles/master.sls"),
    Path("pillar/metalk8s/roles/minion.sls"),
    Path("pillar/metalk8s/roles/node.sls"),
    targets.TemplateFile(
        task_name="top.sls",
        source=constants.ROOT / "pillar" / "top.sls.in",
        destination=constants.ISO_ROOT / "pillar" / "top.sls",
        context={"VERSION": versions.VERSION},
        file_dep=[versions.VERSION_FILE],
    ),
)

METALK8S_OPERATOR_MANIFESTS: Path = (
    constants.METALK8S_OPERATOR_ROOT / "deploy" / "manifests.yaml"
)
STORAGE_OPERATOR_MANIFESTS: Path = (
    constants.STORAGE_OPERATOR_ROOT / "deploy" / "manifests.yaml"
)

LOKI_DASHBOARD: Path = constants.ROOT / "charts/loki-dashboard.json"
LOGS_DASHBOARD: Path = constants.ROOT / "charts/logs-dashboard.json"
FLUENT_BIT_DASHBOARD: Path = constants.ROOT.joinpath("charts/fluent-bit-dashboard.json")
NGINX_INGRESS_DASHBOARDS: Dict[str, Path] = {
    "NginxIngressDashboard": constants.ROOT.joinpath(
        "charts/ingress-nginx-dashboard.json"
    ),
    "NginxIngressPerformanceDashboard": constants.ROOT.joinpath(
        "charts/ingress-nginx-performance-dashboard.json"
    ),
}

SCALITY_LOGO: Path = constants.UI_ASSETS / "login/logo.png"
SCALITY_FAVICON: Path = constants.UI_ASSETS / "login/favicon.png"
LOGIN_STYLE: Path = constants.UI_ASSETS / "login/styles.css"

# List of salt files to install.
SALT_FILES: Tuple[Union[Path, targets.AtomicTarget], ...] = (
    targets.TemplateFile(
        task_name="top.sls",
        source=constants.ROOT / "salt" / "top.sls.in",
        destination=constants.ISO_ROOT / "salt" / "top.sls",
        context={"VERSION": versions.VERSION},
        file_dep=[versions.VERSION_FILE],
    ),
    targets.SerializedData(
        task_name="versions.json",
        destination=constants.ISO_ROOT / "salt" / "metalk8s" / "versions.json",
        data=versions.SALT_VERSIONS_JSON,
        renderer=targets.Renderer.JSON,
    ),
    Path("salt/metalk8s/addons/alert-logger/deployed/deployment.sls"),
    Path("salt/metalk8s/addons/alert-logger/deployed/init.sls"),
    Path("salt/metalk8s/addons/alert-logger/deployed/service.sls"),
    Path("salt/metalk8s/addons/alert-tree/deployed.sls"),
    AlertingRulesManifest(
        destination=constants.ISO_ROOT.joinpath(
            "salt/metalk8s/addons/alert-tree/files/prometheus_rule.yaml"
        ),
    ),
    Path("salt/metalk8s/addons/cert-manager/deployed/chart.sls"),
    Path("salt/metalk8s/addons/cert-manager/deployed/init.sls"),
    Path("salt/metalk8s/addons/cert-manager/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/cert-manager/deployed/monitoring/init.sls"),
    Path("salt/metalk8s/addons/cert-manager/deployed/monitoring/servicemonitor.sls"),
    Path("salt/metalk8s/addons/crl-operator/deployed/chart.sls"),
    Path("salt/metalk8s/addons/crl-operator/deployed/init.sls"),
    Path("salt/metalk8s/addons/disk-management-agent/deployed/chart.sls"),
    Path("salt/metalk8s/addons/disk-management-agent/deployed/init.sls"),
    Path("salt/metalk8s/addons/disk-management-agent/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/dex/ca/init.sls"),
    Path("salt/metalk8s/addons/dex/ca/installed.sls"),
    Path("salt/metalk8s/addons/dex/ca/advertised.sls"),
    Path("salt/metalk8s/addons/dex/certs/init.sls"),
    Path("salt/metalk8s/addons/dex/certs/server.sls"),
    Path("salt/metalk8s/addons/dex/config/dex.yaml.j2"),
    Path("salt/metalk8s/addons/dex/deployed/chart.sls"),
    Path("salt/metalk8s/addons/dex/deployed/init.sls"),
    Path("salt/metalk8s/addons/dex/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/dex/deployed/secret.sls"),
    Path("salt/metalk8s/addons/dex/deployed/service-configuration.sls"),
    Path("salt/metalk8s/addons/dex/deployed/tls-secret.sls"),
    Path("salt/metalk8s/addons/dex/deployed/clusterrolebinding.sls"),
    targets.SerializedData(
        task_name="theme-configmap.sls",
        destination=constants.ISO_ROOT.joinpath(
            "salt/metalk8s/addons/dex/deployed/theme-configmap.sls"
        ),
        data=targets.SaltState(
            shebang="#!jinja | metalk8s_kubernetes",
            imports=[],
            content=[
                {
                    "apiVersion": "v1",
                    "kind": "ConfigMap",
                    "metadata": {
                        "name": "dex-login",
                        "namespace": "metalk8s-auth",
                    },
                    "data": {
                        "styles.css": targets.YAMLDocument.text(
                            LOGIN_STYLE.read_text(encoding="utf-8")
                        ),
                    },
                    "binaryData": {
                        "favicon.png": targets.YAMLDocument.bytestring(
                            SCALITY_FAVICON.read_bytes()
                        ),
                        "logo.png": targets.YAMLDocument.bytestring(
                            SCALITY_LOGO.read_bytes()
                        ),
                    },
                }
            ],
        ),
        file_dep=[SCALITY_LOGO, SCALITY_FAVICON, LOGIN_STYLE],
        renderer=targets.Renderer.SLS,
    ),
    Path("salt/metalk8s/addons/dex/deployed/nginx-ingress-ca-cert-configmap.sls"),
    Path("salt/metalk8s/addons/image-cache-agent/deployed/chart.sls"),
    Path("salt/metalk8s/addons/image-cache-agent/deployed/init.sls"),
    Path("salt/metalk8s/addons/image-cache-agent/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/image-cache-agent/deployed/resources.sls"),
    Path("salt/metalk8s/addons/image-cache-agent/post-upgrade.sls"),
    Path("salt/metalk8s/addons/logging/deployed/init.sls"),
    Path("salt/metalk8s/addons/logging/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/logging/fluent-bit/config/fluent-bit.yaml.j2"),
    Path("salt/metalk8s/addons/logging/fluent-bit/deployed/chart.sls"),
    Path("salt/metalk8s/addons/logging/fluent-bit/deployed/configmap.sls"),
    Path("salt/metalk8s/addons/logging/fluent-bit/deployed/init.sls"),
    Path("salt/metalk8s/addons/logging/fluent-bit/deployed/service-configuration.sls"),
    Path("salt/metalk8s/addons/logging/fluent-bit/deployed/secret.sls"),
    Path("salt/metalk8s/addons/logging/loki/config/loki.yaml"),
    Path("salt/metalk8s/addons/logging/loki/deployed/files/logs.json"),
    Path("salt/metalk8s/addons/logging/loki/deployed/files/loki.json"),
    Path("salt/metalk8s/addons/logging/loki/deployed/chart.sls"),
    Path("salt/metalk8s/addons/logging/loki/deployed/datasource.sls"),
    Path("salt/metalk8s/addons/logging/loki/deployed/dashboards.sls"),
    Path("salt/metalk8s/addons/logging/loki/deployed/init.sls"),
    Path("salt/metalk8s/addons/logging/loki/deployed/loki-configuration-secret.sls"),
    Path("salt/metalk8s/addons/logging/loki/deployed/macro.j2"),
    Path("salt/metalk8s/addons/logging/loki/deployed/service.sls"),
    Path("salt/metalk8s/addons/logging/loki/deployed/service-configuration.sls"),
    Path("salt/metalk8s/addons/logging/loki/deployed/workaround-job-dep.sls"),
    targets.TemplateFile(
        task_name="metalk8s-operator.sls",
        source=constants.ROOT.joinpath(
            "salt/metalk8s/addons/metalk8s-operator/deployed/manifests.sls.in"
        ),
        destination=constants.ISO_ROOT.joinpath(
            "salt/metalk8s/addons/metalk8s-operator/deployed/manifests.sls"
        ),
        context={"Manifests": METALK8S_OPERATOR_MANIFESTS.read_text(encoding="utf-8")},
        file_dep=[METALK8S_OPERATOR_MANIFESTS],
    ),
    Path("salt/metalk8s/addons/metalk8s-operator/deployed/init.sls"),
    Path("salt/metalk8s/addons/node-problem-detector/deployed/chart.sls"),
    Path("salt/metalk8s/addons/node-problem-detector/deployed/init.sls"),
    Path("salt/metalk8s/addons/node-problem-detector/deployed/wp-monitor.sls"),
    Path(
        "salt/metalk8s/addons/node-problem-detector/deployed/",
        "workload-plane-alerts-rules.sls",
    ),
    Path("salt/metalk8s/addons/metalk8s-registry-operator/deployed/chart.sls"),
    Path("salt/metalk8s/addons/metalk8s-registry-operator/deployed/init.sls"),
    Path("salt/metalk8s/addons/metalk8s-registry-operator/deployed/monitoring.sls"),
    Path("salt/metalk8s/addons/metalk8s-registry-operator/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/metalk8s-registry-operator/deployed/registry.sls"),
    Path(
        "salt/metalk8s/addons/metalk8s-registry-operator/deployed/",
        "servicemonitor.sls",
    ),
    Path(
        "salt/metalk8s/addons/metalk8s-registry-operator/deployed/",
        "registry-namespace.sls",
    ),
    Path(
        "salt/metalk8s/addons/metalk8s-registry-operator/deployed/registry-certs/",
        "init.sls",
    ),
    Path(
        "salt/metalk8s/addons/metalk8s-registry-operator/deployed/registry-certs/",
        "bootstrap.sls",
    ),
    Path(
        "salt/metalk8s/addons/metalk8s-registry-operator/deployed/registry-certs/",
        "registry.sls",
    ),
    Path(
        "salt/metalk8s/addons/metalk8s-registry-operator/deployed/registry-certs/",
        "mtls.sls",
    ),
    Path("salt/metalk8s/addons/node-warden-operator/deployed/chart.sls"),
    Path("salt/metalk8s/addons/node-warden-operator/deployed/init.sls"),
    Path("salt/metalk8s/addons/node-warden-operator/deployed/policy.sls"),
    Path(
        "salt/metalk8s/addons/node-warden-operator/deployed/",
        "workload-plane-alerts-rules.sls",
    ),
    Path("salt/metalk8s/addons/prometheus-adapter/deployed/chart.sls"),
    Path("salt/metalk8s/addons/prometheus-adapter/deployed/init.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/macros.j2"),
    Path("salt/metalk8s/addons/prometheus-operator/pre-upgrade.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/post-cleanup.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/post-downgrade.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/post-upgrade.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/config/alertmanager.yaml"),
    Path("salt/metalk8s/addons/prometheus-operator/config/grafana.yaml.j2"),
    Path("salt/metalk8s/addons/prometheus-operator/config/prometheus.yaml"),
    Path("salt/metalk8s/addons/prometheus-operator/config/thanos.yaml"),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/",
        "alertmanager-configuration-secret.sls",
    ),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/files/",
        "email-subject.tmpl",
    ),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/chart.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/dashboards.sls"),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/files/",
        "node-exporter-full.json",
    ),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/grafana-ini-configmap.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/init.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/namespace.sls"),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/",
        "node-alerts-rules.sls",
    ),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/",
        "kube-alerts-rules.sls",
    ),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/service-configuration.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/thanos-chart.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/thanos-query-sd-files.sls"),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/oidc-proxy-rbac.sls"),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/",
        "oidc-proxy-restart-script.sls",
    ),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/files/",
        "restart-on-ca-change.py",
    ),
    Path("salt/metalk8s/addons/prometheus-operator/deployed/oidc-proxy-prometheus.sls"),
    Path(
        "salt/metalk8s/addons/prometheus-operator/deployed/oidc-proxy-alertmanager.sls"
    ),
    Path("salt/metalk8s/addons/ui/deployed/dependencies.sls"),
    Path("salt/metalk8s/addons/ui/deployed/ingress.sls"),
    Path("salt/metalk8s/addons/ui/deployed/init.sls"),
    Path("salt/metalk8s/addons/ui/deployed/ui-operator-cr.sls"),
    Path("salt/metalk8s/addons/ui/deployed/ui-operator-post-install.sls"),
    Path("salt/metalk8s/addons/ui/config/metalk8s-ui-config.yaml.j2"),
    Path("salt/metalk8s/addons/ui/config/metalk8s-shell-ui-config.yaml.j2"),
    Path("salt/metalk8s/addons/ui/config/workloadplane-shell-ui-config.yaml.j2"),
    Path("salt/metalk8s/addons/ui/post-upgrade.sls"),
    Path("salt/metalk8s/addons/ui-operator/deployed/init.sls"),
    Path("salt/metalk8s/addons/ui-operator/deployed/manifests.sls"),
    Path("salt/metalk8s/addons/ui-operator/deployed/namespace.sls"),
    targets.TemplateFile(
        task_name="ui-operator-crds.sls",
        source=constants.ROOT.joinpath(
            "salt/metalk8s/addons/ui-operator/deployed/crds.sls.in"
        ),
        destination=constants.ISO_ROOT.joinpath(
            "salt/metalk8s/addons/ui-operator/deployed/crds.sls"
        ),
        context={"CRDs": _download_ui_operator_crds()},
    ),
    Path("salt/metalk8s/addons/ui-operator/deployed/rbac.sls"),
    Path("salt/metalk8s/addons/ui-operator/post-upgrade.sls"),
    Path("salt/metalk8s/addons/shell-ui/deployed/init.sls"),
    Path("salt/metalk8s/addons/shell-ui/deployed/ui-operator-cr.sls"),
    Path("salt/metalk8s/addons/solutions/deployed/configmap.sls"),
    Path("salt/metalk8s/addons/solutions/deployed/init.sls"),
    Path("salt/metalk8s/addons/solutions/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/storageclass/deployed.sls"),
    targets.TemplateFile(
        task_name="storage-operator.sls",
        source=constants.ROOT.joinpath(
            "salt/metalk8s/addons/volumes/deployed/manifests.sls.in"
        ),
        destination=constants.ISO_ROOT.joinpath(
            "salt/metalk8s/addons/volumes/deployed/manifests.sls"
        ),
        context={"Manifests": STORAGE_OPERATOR_MANIFESTS.read_text(encoding="utf-8")},
        file_dep=[STORAGE_OPERATOR_MANIFESTS],
    ),
    Path("salt/metalk8s/addons/volumes/deployed/init.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/ca/init.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/ca/installed.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/ca/advertised.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/certs/init.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/certs/server.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/init.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/chart.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/namespace.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/tls-secret.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/service-configuration.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/config-map.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/config/ingress-controller.yaml.j2"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/dashboards.sls"),
    Path("salt/metalk8s/addons/nginx-ingress/deployed/files/ingress-nginx.json"),
    Path(
        "salt/metalk8s/addons/nginx-ingress/deployed/files/",
        "ingress-nginx-performance.json",
    ),
    Path("salt/metalk8s/addons/nginx-ingress-control-plane/certs/init.sls"),
    Path("salt/metalk8s/addons/nginx-ingress-control-plane/certs/server.sls"),
    Path("salt/metalk8s/addons/nginx-ingress-control-plane/deployed/init.sls"),
    Path("salt/metalk8s/addons/nginx-ingress-control-plane/deployed/chart.sls"),
    Path("salt/metalk8s/addons/nginx-ingress-control-plane/deployed/config-map.sls"),
    Path(
        "salt/metalk8s/addons/nginx-ingress-control-plane/deployed/",
        "service-configuration.sls",
    ),
    Path(
        "salt/metalk8s/addons/nginx-ingress-control-plane/config/",
        "ingress-controller.yaml.j2",
    ),
    Path("salt/metalk8s/addons/nginx-ingress-control-plane/deployed/tls-secret.sls"),
    Path("salt/metalk8s/backup/certs/ca.sls"),
    Path("salt/metalk8s/backup/certs/server.sls"),
    Path("salt/metalk8s/backup/configured.sls"),
    Path("salt/metalk8s/backup/deployed/configmap-ca-cert.sls"),
    Path("salt/metalk8s/backup/deployed/configmap-nginx-config.sls"),
    Path("salt/metalk8s/backup/deployed/deployment.sls"),
    Path("salt/metalk8s/backup/deployed/init.sls"),
    Path("salt/metalk8s/backup/deployed/networkpolicy.sls"),
    Path("salt/metalk8s/backup/deployed/secret-credentials.sls"),
    Path("salt/metalk8s/backup/deployed/secret-tls.sls"),
    Path("salt/metalk8s/backup/deployed/service.sls"),
    Path("salt/metalk8s/beacon/certificates.sls"),
    Path("salt/metalk8s/container-engine/containerd/files/50-metalk8s.conf.j2"),
    Path("salt/metalk8s/container-engine/containerd/init.sls"),
    Path("salt/metalk8s/container-engine/containerd/installed.sls"),
    Path("salt/metalk8s/container-engine/containerd/running.sls"),
    Path("salt/metalk8s/container-engine/init.sls"),
    Path("salt/metalk8s/container-engine/running.sls"),
    Path("salt/metalk8s/defaults.yaml"),
    Path("salt/metalk8s/deployed/core.sls"),
    Path("salt/metalk8s/deployed/init.sls"),
    Path("salt/metalk8s/image-cache/files/containerd-image-preload-boot.service.j2"),
    Path("salt/metalk8s/image-cache/flat-archives-absent.sls"),
    Path("salt/metalk8s/image-cache/init.sls"),
    Path("salt/metalk8s/image-cache/installed.sls"),
    Path("salt/metalk8s/image-cache/provisioned.sls"),
    Path("salt/metalk8s/image-cache/pulled.sls"),
    Path("salt/metalk8s/image-cache/variants.jinja"),
    Path("salt/metalk8s/internal/bootstrap/post-upgrade.sls"),
    Path("salt/metalk8s/internal/preflight/init.sls"),
    Path("salt/metalk8s/internal/preflight/mandatory.sls"),
    Path("salt/metalk8s/sreport/init.sls"),
    Path("salt/metalk8s/sreport/installed.sls"),
    Path("salt/metalk8s/kubectl/configured.sls"),
    Path("salt/metalk8s/kubectl/init.sls"),
    Path("salt/metalk8s/kubectl/installed.sls"),
    Path("salt/metalk8s/kubernetes/admin/deployed.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/certs/etcd-client.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/certs/front-proxy-client.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/certs/init.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/certs/kubelet-client.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/certs/server.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/init.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/installed.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/authnconfig.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/cryptconfig.sls"),
    Path("salt/metalk8s/kubernetes/apiserver/kubeconfig.sls"),
    Path("salt/metalk8s/kubernetes/apiserver-proxy/files/apiserver-proxy.conf.j2"),
    Path("salt/metalk8s/kubernetes/apiserver-proxy/files/apiserver-proxy.yaml.j2"),
    Path("salt/metalk8s/kubernetes/apiserver-proxy/init.sls"),
    Path("salt/metalk8s/kubernetes/apiserver-proxy/installed.sls"),
    Path("salt/metalk8s/kubernetes/ca/advertised.sls"),
    Path("salt/metalk8s/kubernetes/ca/etcd/advertised.sls"),
    Path("salt/metalk8s/kubernetes/ca/etcd/init.sls"),
    Path("salt/metalk8s/kubernetes/ca/etcd/installed.sls"),
    Path("salt/metalk8s/kubernetes/ca/front-proxy/advertised.sls"),
    Path("salt/metalk8s/kubernetes/ca/front-proxy/init.sls"),
    Path("salt/metalk8s/kubernetes/ca/front-proxy/installed.sls"),
    Path("salt/metalk8s/kubernetes/ca/init.sls"),
    Path("salt/metalk8s/kubernetes/ca/kubernetes/advertised.sls"),
    Path("salt/metalk8s/kubernetes/ca/kubernetes/exported.sls"),
    Path("salt/metalk8s/kubernetes/ca/kubernetes/init.sls"),
    Path("salt/metalk8s/kubernetes/ca/kubernetes/installed.sls"),
    Path("salt/metalk8s/kubernetes/cni/calico/deployed.sls"),
    Path("salt/metalk8s/kubernetes/controller-manager/init.sls"),
    Path("salt/metalk8s/kubernetes/controller-manager/installed.sls"),
    Path("salt/metalk8s/kubernetes/controller-manager/kubeconfig.sls"),
    Path("salt/metalk8s/kubernetes/coredns/deployed.sls"),
    Path("salt/metalk8s/kubernetes/coredns/files/coredns-deployment.yaml.j2"),
    Path("salt/metalk8s/kubernetes/files/control-plane-manifest.yaml.j2"),
    Path("salt/metalk8s/kubernetes/etcd/certs/healthcheck-client.sls"),
    Path("salt/metalk8s/kubernetes/etcd/certs/init.sls"),
    Path("salt/metalk8s/kubernetes/etcd/certs/peer.sls"),
    Path("salt/metalk8s/kubernetes/etcd/certs/server.sls"),
    Path("salt/metalk8s/kubernetes/etcd/files/manifest.yaml.j2"),
    Path("salt/metalk8s/kubernetes/etcd/init.sls"),
    Path("salt/metalk8s/kubernetes/etcd/installed.sls"),
    Path("salt/metalk8s/kubernetes/etcd/prepared.sls"),
    Path("salt/metalk8s/kubernetes/kubelet/configured.sls"),
    Path("salt/metalk8s/kubernetes/kubelet/files/kubeadm.env.j2"),
    Path("salt/metalk8s/kubernetes/kubelet/files/service-standalone-systemd.conf.j2"),
    Path("salt/metalk8s/kubernetes/kubelet/files/service-systemd.conf.j2"),
    Path("salt/metalk8s/kubernetes/kubelet/init.sls"),
    Path("salt/metalk8s/kubernetes/kubelet/installed.sls"),
    Path("salt/metalk8s/kubernetes/kubelet/running.sls"),
    Path("salt/metalk8s/kubernetes/kubelet/standalone.sls"),
    Path("salt/metalk8s/kubernetes/kube-proxy/deployed.sls"),
    Path("salt/metalk8s/kubernetes/mark-control-plane/deployed.sls"),
    targets.TemplateFile(
        task_name="Bootstrap k8s node update file",
        source=constants.ROOT.joinpath(
            "salt",
            "metalk8s",
            "kubernetes",
            "mark-control-plane",
            "files",
            "bootstrap_node_update.yaml.j2.in",
        ),
        destination=constants.ISO_ROOT.joinpath(
            "salt",
            "metalk8s",
            "kubernetes",
            "mark-control-plane",
            "files",
            "bootstrap_node_update.yaml.j2",
        ),
        context={"VERSION": versions.VERSION},
        file_dep=[versions.VERSION_FILE],
    ),
    Path("salt/metalk8s/kubernetes/sa/advertised.sls"),
    Path("salt/metalk8s/kubernetes/sa/init.sls"),
    Path("salt/metalk8s/kubernetes/sa/installed.sls"),
    Path("salt/metalk8s/kubernetes/scheduler/init.sls"),
    Path("salt/metalk8s/kubernetes/scheduler/installed.sls"),
    Path("salt/metalk8s/kubernetes/scheduler/kubeconfig.sls"),
    Path("salt/metalk8s/macro.sls"),
    Path("salt/metalk8s/map.jinja"),
    Path("salt/metalk8s/node/grains.sls"),
    Path("salt/metalk8s/orchestrate/apiserver.sls"),
    Path("salt/metalk8s/orchestrate/deploy_node.sls"),
    Path("salt/metalk8s/orchestrate/patch_kubesystem_namespace.sls"),
    Path("salt/metalk8s/orchestrate/etcd.sls"),
    Path("salt/metalk8s/orchestrate/register_etcd.sls"),
    Path("salt/metalk8s/orchestrate/backup/files/job.yaml.j2"),
    Path("salt/metalk8s/orchestrate/backup/replication.sls"),
    Path("salt/metalk8s/orchestrate/bootstrap/init.sls"),
    Path("salt/metalk8s/orchestrate/bootstrap/accept-minion.sls"),
    Path("salt/metalk8s/orchestrate/bootstrap/pre-downgrade.sls"),
    Path("salt/metalk8s/orchestrate/bootstrap/pre-upgrade.sls"),
    Path("salt/metalk8s/orchestrate/certs/renew.sls"),
    Path("salt/metalk8s/orchestrate/downgrade/init.sls"),
    Path("salt/metalk8s/orchestrate/downgrade/pre.sls"),
    Path("salt/metalk8s/orchestrate/downgrade/post.sls"),
    Path("salt/metalk8s/orchestrate/update-control-plane-ingress-ip.sls"),
    Path("salt/metalk8s/orchestrate/upgrade/init.sls"),
    Path("salt/metalk8s/orchestrate/upgrade/nodes.jinja"),
    Path("salt/metalk8s/orchestrate/upgrade/pre.sls"),
    Path("salt/metalk8s/orchestrate/upgrade/post.sls"),
    Path("salt/metalk8s/orchestrate/upgrade/salt-minions.sls"),
    Path("salt/metalk8s/orchestrate/solutions/import-components.sls"),
    Path("salt/metalk8s/orchestrate/solutions/prepare-environment.sls"),
    Path("salt/metalk8s/orchestrate/solutions/deploy-components.sls"),
    Path("salt/metalk8s/orchestrate/solutions/files/operator/configmap.yaml.j2"),
    Path("salt/metalk8s/orchestrate/solutions/files/operator/deployment.yaml.j2"),
    Path(
        "salt/metalk8s/orchestrate/solutions/files/operator/"
        "metrics_auth_clusterrole.yaml.j2"
    ),
    Path(
        "salt/metalk8s/orchestrate/solutions/files/operator/"
        "metrics_auth_clusterrolebinding.yaml.j2"
    ),
    Path(
        "salt/metalk8s/orchestrate/solutions/files/operator/metrics_certificate.yaml.j2"
    ),
    Path("salt/metalk8s/orchestrate/solutions/files/operator/metrics_issuer.yaml.j2"),
    Path("salt/metalk8s/orchestrate/solutions/files/operator/metrics_service.yaml.j2"),
    Path("salt/metalk8s/orchestrate/solutions/files/operator/role_binding.yaml.j2"),
    Path("salt/metalk8s/orchestrate/solutions/files/operator/service_account.yaml.j2"),
    Path("salt/metalk8s/orchestrate/solutions/files/operator/service_monitor.yaml.j2"),
    Path("salt/metalk8s/archives/configured.sls"),
    Path("salt/metalk8s/archives/init.sls"),
    Path("salt/metalk8s/archives/mounted.sls"),
    Path("salt/metalk8s/archives/unmounted.sls"),
    Path("salt/metalk8s/service-configuration/deployed/init.sls"),
    targets.TemplateFile(
        task_name="salt/metalk8s/reactor/certs/renew.sls",
        source=constants.ROOT.joinpath(
            "salt", "metalk8s", "reactor", "certs", "renew.sls.in"
        ),
        destination=constants.ISO_ROOT.joinpath(
            "salt", "metalk8s", "reactor", "certs", "renew.sls"
        ),
        context={"VERSION": versions.VERSION},
        file_dep=[versions.VERSION_FILE],
    ),
    Path("salt/metalk8s/repo/configured.sls"),
    Path("salt/metalk8s/repo/deployed.sls"),
    Path("salt/metalk8s/repo/files/nginx.conf.j2"),
    Path("salt/metalk8s/repo/files/metalk8s-registry-config.inc.j2"),
    Path("salt/metalk8s/repo/files/repositories-manifest.yaml.j2"),
    Path("salt/metalk8s/repo/init.sls"),
    Path("salt/metalk8s/repo/installed.sls"),
    Path("salt/metalk8s/repo/macro.sls"),
    Path("salt/metalk8s/repo/redhat.sls"),
    Path("salt/metalk8s/roles/bootstrap/absent.sls"),
    Path("salt/metalk8s/roles/bootstrap/init.sls"),
    Path("salt/metalk8s/roles/bootstrap/local.sls"),
    Path("salt/metalk8s/roles/ca/absent.sls"),
    Path("salt/metalk8s/roles/ca/init.sls"),
    Path("salt/metalk8s/roles/etcd/absent.sls"),
    Path("salt/metalk8s/roles/etcd/init.sls"),
    Path("salt/metalk8s/roles/infra/init.sls"),
    Path("salt/metalk8s/roles/infra/absent.sls"),
    Path("salt/metalk8s/roles/internal/early-stage-bootstrap.sls"),
    Path("salt/metalk8s/roles/master/absent.sls"),
    Path("salt/metalk8s/roles/master/init.sls"),
    Path("salt/metalk8s/roles/minion/init.sls"),
    Path("salt/metalk8s/roles/node/absent.sls"),
    Path("salt/metalk8s/roles/node/init.sls"),
    Path("salt/metalk8s/roles/registry/init.sls"),
    Path("salt/metalk8s/roles/registry/absent.sls"),
    Path("salt/metalk8s/salt/master/configured.sls"),
    Path("salt/metalk8s/salt/master/deployed.sls"),
    Path("salt/metalk8s/salt/master/files/master-99-metalk8s.conf.j2"),
    Path("salt/metalk8s/salt/master/files/salt-master-manifest.yaml.j2"),
    Path("salt/metalk8s/salt/master/files/ssh-preflight.sh"),
    Path("salt/metalk8s/salt/master/init.sls"),
    Path("salt/metalk8s/salt/master/installed.sls"),
    Path("salt/metalk8s/salt/master/kubeconfig.sls"),
    Path("salt/metalk8s/salt/master/certs/etcd-client.sls"),
    Path("salt/metalk8s/salt/master/certs/init.sls"),
    Path("salt/metalk8s/salt/master/certs/salt-api.sls"),
    Path("salt/metalk8s/salt/minion/configured.sls"),
    Path("salt/metalk8s/salt/minion/files/minion-99-metalk8s.conf.j2"),
    Path("salt/metalk8s/salt/minion/init.sls"),
    Path("salt/metalk8s/salt/minion/installed.sls"),
    Path("salt/metalk8s/salt/minion/local.sls"),
    Path("salt/metalk8s/salt/minion/restart.sls"),
    Path("salt/metalk8s/solutions/available.sls"),
    Path("salt/metalk8s/solutions/init.sls"),
    Path("salt/metalk8s/utils/init.sls"),
    Path("salt/metalk8s/utils/httpd-tools/init.sls"),
    Path("salt/metalk8s/utils/httpd-tools/installed.sls"),
    Path("salt/metalk8s/volumes/init.sls"),
    Path("salt/metalk8s/volumes/installed.sls"),
    Path("salt/metalk8s/volumes/prepared.sls"),
    Path("salt/metalk8s/volumes/unprepared.sls"),
    Path("salt/metalk8s/volumes/files/metalk8s-sparse-volume@.service"),
    Path("salt/metalk8s/volumes/files/sparse_volume_cleanup.py"),
    Path("salt/_auth/kubernetes_rbac.py"),
    Path("salt/_beacons/cert_info.py"),
    Path("salt/_beacons/metalk8s_kubeconfig_info.py"),
    Path("salt/_modules/containerd.py"),
    Path("salt/_modules/cri.py"),
    Path("salt/_modules/metalk8s.py"),
    Path("salt/_modules/metalk8s_checks.py"),
    Path("salt/_modules/metalk8s_cordon.py"),
    Path("salt/_modules/metalk8s_drain.py"),
    Path("salt/_modules/metalk8s_etcd.py"),
    Path("salt/_modules/metalk8s_grafana.py"),
    Path("salt/_modules/metalk8s_kubeconfig.py"),
    Path("salt/_modules/metalk8s_kubernetes.py"),
    Path("salt/_modules/metalk8s_kubernetes_cronjob.py"),
    Path("salt/_modules/metalk8s_kubernetes_utils.py"),
    Path("salt/_modules/metalk8s_monitoring.py"),
    Path("salt/_modules/metalk8s_network.py"),
    Path("salt/_modules/metalk8s_os.py"),
    Path("salt/_modules/metalk8s_package_manager_yum.py"),
    Path("salt/_modules/metalk8s_service_configuration.py"),
    Path("salt/_modules/metalk8s_solutions.py"),
    Path("salt/_modules/metalk8s_solutions_k8s.py"),
    Path("salt/_modules/metalk8s_sysctl.py"),
    Path("salt/_modules/metalk8s_volumes.py"),
    Path("salt/_pillar/metalk8s.py"),
    Path("salt/_pillar/metalk8s_endpoints.py"),
    Path("salt/_pillar/metalk8s_etcd.py"),
    Path("salt/_pillar/metalk8s_nodes.py"),
    Path("salt/_pillar/metalk8s_private.py"),
    Path("salt/_pillar/metalk8s_solutions.py"),
    Path("salt/_renderers/metalk8s_kubernetes.py"),
    Path("salt/_roster/kubernetes_nodes.py"),
    Path("salt/_runners/metalk8s_checks.py"),
    Path("salt/_runners/metalk8s_saltutil.py"),
    Path("salt/_states/containerd.py"),
    Path("salt/_states/kubeconfig.py"),
    Path("salt/_states/metalk8s.py"),
    Path("salt/_states/metalk8s_checks.py"),
    Path("salt/_states/metalk8s_cordon.py"),
    Path("salt/_states/metalk8s_drain.py"),
    Path("salt/_states/metalk8s_etcd.py"),
    Path("salt/_states/metalk8s_image_cache.py"),
    Path("salt/_states/metalk8s_kubernetes.py"),
    Path("salt/_states/metalk8s_package_manager.py"),
    Path("salt/_states/metalk8s_sysctl.py"),
    Path("salt/_states/metalk8s_volumes.py"),
    Path("salt/_utils/metalk8s_kubernetes.py"),
    Path("salt/_utils/metalk8s_utils.py"),
    Path("salt/_utils/pillar_utils.py"),
    Path("salt/_utils/volume_utils.py"),
    CommonStaticContainerRegistry(
        destination=Path(
            constants.ISO_ROOT,
            "salt/metalk8s/repo/files",
            f"{config.PROJECT_NAME.lower()}-registry-common.inc",
        )
    ),
    StaticContainerRegistry(
        root=constants.ISO_IMAGE_ROOT,
        server_root=(
            f"${config.PROJECT_NAME.lower()}_"
            f"{versions.VERSION.replace('.', '_').replace('-', '_')}_images"
        ),
        name_prefix=f"{config.PROJECT_NAME.lower()}-{versions.VERSION}/",
        destination=Path(
            constants.ISO_ROOT,
            "salt/metalk8s/repo/files",
            f"{config.PROJECT_NAME.lower()}-registry.inc",
        ),
        task_dep=["images"],
    ),
)


FILE_TREES: Tuple[targets.FileTree, ...] = (
    targets.FileTree(
        basename="_deploy_salt_tree",
        files=PILLAR_FILES,
        destination_directory=constants.ISO_ROOT,
        task_dep=["_iso_mkdir_root"],
    ),
    targets.FileTree(
        basename="_deploy_salt_tree",
        files=SALT_FILES,
        destination_directory=constants.ISO_ROOT,
        task_dep=["_iso_mkdir_root"],
    ),
)


__all__ = utils.export_only_tasks(__name__)
