from unittest import TestCase
from unittest.mock import MagicMock, patch

from salt.exceptions import CommandExecutionError

from _pillar import metalk8s_registry
from _utils import pillar_utils

from tests.unit import mixins

KUBECONFIG = "/etc/salt/master-kubeconfig.conf"
ENDPOINTS = [
    {
        "ip": "10.0.0.2",
        "node_name": "node-1",
        "ports": {"https": 5000},
        "ready": True,
    }
]
CA = "-----BEGIN CERTIFICATE-----\n<registry CA>\n-----END CERTIFICATE-----\n"
MIRROR = {"data": {"ca.crt": CA, "hosts.toml": "<hosts>"}}


class Metalk8sRegistryTestCase(TestCase, mixins.LoaderModuleMockMixin):
    """Tests for the `metalk8s_registry` ext_pillar."""

    loader_module = metalk8s_registry
    loader_module_globals = {
        "__utils__": {
            "pillar_utils.errors_to_dict": pillar_utils.errors_to_dict,
            "pillar_utils.promote_errors": pillar_utils.promote_errors,
        },
    }

    @staticmethod
    def _mock(value):
        """Mock a call returning `value`, or raising it if an exception."""
        if isinstance(value, Exception):
            return MagicMock(side_effect=value)
        return MagicMock(return_value=value)

    def _pillar(self, endpoints=None, mirror=None, kubeconfig_exists=True):
        salt_dict = {
            "metalk8s_kubernetes.get_service_endpoints": self._mock(endpoints),
            "metalk8s_kubernetes.get_object": self._mock(mirror),
        }
        with patch.dict(metalk8s_registry.__salt__, salt_dict), patch(
            "os.path.isfile", MagicMock(return_value=kubeconfig_exists)
        ):
            result = metalk8s_registry.ext_pillar("node-2", {}, KUBECONFIG)
        return result["metalk8s"], salt_dict

    def test_virtual(self):
        with patch.dict(
            metalk8s_registry.__salt__, {"metalk8s_kubernetes.get_object": None}
        ):
            self.assertEqual(metalk8s_registry.__virtual__(), "metalk8s_registry")

    def test_virtual_without_kubernetes(self):
        with patch.dict(metalk8s_registry.__salt__, {}, clear=True):
            self.assertEqual(
                metalk8s_registry.__virtual__(),
                (False, "Missing metalk8s_kubernetes module"),
            )

    def test_registry(self):
        metalk8s, salt_dict = self._pillar(ENDPOINTS, MIRROR)
        self.assertEqual(metalk8s, {"registry": {"endpoints": ENDPOINTS, "ca": CA}})
        salt_dict["metalk8s_kubernetes.get_service_endpoints"].assert_called_once_with(
            "metalk8s-registry-server", "metalk8s-registry", kubeconfig=KUBECONFIG
        )
        salt_dict["metalk8s_kubernetes.get_object"].assert_called_once_with(
            kind="ConfigMap",
            apiVersion="v1",
            name="metalk8s-registry-containerd-mirror",
            namespace="metalk8s-registry",
            kubeconfig=KUBECONFIG,
        )

    def test_no_ready_server(self):
        # Before the registry is deployed, or while no server is Ready.
        metalk8s, _ = self._pillar(
            CommandExecutionError("Unable to get kubernetes endpoints"), MIRROR
        )
        self.assertNotIn("endpoints", metalk8s["registry"])
        self.assertEqual(metalk8s["registry"]["ca"], CA)
        self.assertEqual(
            metalk8s["registry"]["_errors"], ["Unable to get kubernetes endpoints"]
        )
        self.assertEqual(metalk8s["_errors"], metalk8s["registry"]["_errors"])

    def test_no_mirror_configuration(self):
        for mirror in (None, {"data": {"hosts.toml": "<hosts>"}}):
            with self.subTest(mirror=mirror):
                metalk8s, _ = self._pillar(ENDPOINTS, mirror)
                self.assertEqual(metalk8s["registry"]["endpoints"], ENDPOINTS)
                self.assertNotIn("ca", metalk8s["registry"])
                self.assertIn(
                    "No registry CA in ConfigMap metalk8s-registry-containerd-mirror",
                    metalk8s["registry"]["_errors"][0],
                )

    def test_unreadable_mirror_configuration(self):
        metalk8s, _ = self._pillar(ENDPOINTS, CommandExecutionError("API down"))
        self.assertEqual(metalk8s["registry"]["_errors"], ["API down"])

    def test_no_kubeconfig(self):
        metalk8s, salt_dict = self._pillar(kubeconfig_exists=False)
        salt_dict["metalk8s_kubernetes.get_service_endpoints"].assert_not_called()
        self.assertEqual(
            metalk8s["registry"],
            {"_errors": [f"metalk8s_registry: kubeconfig not found at {KUBECONFIG}"]},
        )
