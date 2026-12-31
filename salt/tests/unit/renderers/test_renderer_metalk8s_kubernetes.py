import os
from unittest import TestCase

from parameterized import parameterized
from salt.exceptions import SaltRenderError

from _renderers import metalk8s_kubernetes

from tests.unit import mixins

MANIFEST = """
apiVersion: v1
kind: ConfigMap
metadata:
  name: my-config
  namespace: default
data:
  key: value
"""

POLICY_SLS = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "..",
    "..",
    "metalk8s",
    "addons",
    "node-warden-operator",
    "deployed",
    "policy.sls",
)

POLICY_STEP_NAME = (
    "Apply warden.scality.com/v1alpha1/NodeRemediationPolicy "
    "'workload-plane-isolation'"
)


class Metalk8sKubernetesRendererTestCase(TestCase, mixins.LoaderModuleMockMixin):
    """Tests for the `metalk8s_kubernetes` renderer."""

    loader_module = metalk8s_kubernetes
    loader_module_globals = {"__pillar__": {}}

    def _args(self, rendered, step_name):
        self.assertIn(step_name, rendered)
        (state_func,) = rendered[step_name].values()
        merged = {}
        for arg in state_func:
            merged.update(arg)
        return state_func, merged

    @parameterized.expand(
        [
            (
                "attempts and interval",
                "retry_attempts=10&retry_interval=10",
                {"retry": {"attempts": 10, "interval": 10}},
            ),
            ("attempts only", "retry_attempts=5", {"retry": {"attempts": 5}}),
        ]
    )
    def test_retry(self, _, argline, expected):
        rendered = metalk8s_kubernetes.render(MANIFEST, argline=argline)
        _, args = self._args(rendered, "Apply v1/ConfigMap 'default/my-config'")
        self.assertEqual(args["retry"], expected["retry"])

    def test_retry_with_absent(self):
        rendered = metalk8s_kubernetes.render(
            MANIFEST, argline="absent=True&retry_attempts=3"
        )
        (step_name,) = rendered.keys()
        self.assertEqual(step_name, "Remove v1/ConfigMap 'default/my-config'")
        (state_func,) = rendered[step_name].keys()
        self.assertEqual(state_func, "metalk8s_kubernetes.object_absent")
        self.assertIn({"retry": {"attempts": 3}}, rendered[step_name][state_func])

    @parameterized.expand(
        [
            ("attempts", "retry_attempts=abc"),
            ("interval", "retry_attempts=5&retry_interval=abc"),
        ]
    )
    def test_retry_invalid(self, _, argline):
        with self.assertRaises(SaltRenderError):
            metalk8s_kubernetes.render(MANIFEST, argline=argline)

    @parameterized.expand([("empty", ""), ("other options", "context=foo")])
    def test_no_retry(self, _, argline):
        rendered = metalk8s_kubernetes.render(MANIFEST, argline=argline)
        (step_name,) = rendered.keys()
        (state_func,) = rendered[step_name].keys()
        args = rendered[step_name][state_func]
        self.assertFalse(any("retry" in arg for arg in args))
        self.assertEqual(
            [list(arg.keys())[0] for arg in args],
            ["name", "kubeconfig", "context", "manifest"],
        )

    def test_policy_retry(self):
        with open(POLICY_SLS, encoding="utf-8") as handle:
            shebang, body = handle.read().split("\n", 1)

        self.assertTrue(shebang.startswith("#!"))
        argline = shebang.split("metalk8s_kubernetes", 1)[1].strip()

        rendered = metalk8s_kubernetes.render(body, argline=argline)
        _, args = self._args(rendered, POLICY_STEP_NAME)
        self.assertGreaterEqual(args["retry"]["attempts"], 10)
