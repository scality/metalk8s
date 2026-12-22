include:
  - metalk8s.addons.cert-manager.deployed
  - .namespace
  - .chart
  - .registry-namespace
  - .registry-certs
  - .archive
  - .registry

Wait for Operator Webhook Certificate:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_object_ready(
        apiVersion='cert-manager.io/v1', kind=Certificate,
        name="metalk8s-registry-operator-serving-cert",
        namespace="metalk8s-registry-system")
    - comment: Wait for metalk8s-registry-operator webhook certificate to be Ready
    - retry:
        attempts: 30
    - require:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.chart

Wait for Registry Operator to be Ready:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_object_ready(
        apiVersion='apps/v1', kind=Deployment,
        name="metalk8s-registry-operator-controller-manager",
        namespace="metalk8s-registry-system")
    - comment: Wait for metalk8s-registry-operator to be Ready
    - retry:
        attempts: 30
    - require:
      - sls: metalk8s.addons.cert-manager.deployed
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.namespace
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.chart
      - test: Wait for Operator Webhook Certificate
    - require_in:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.archive
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry

# The API server rejects the Registry CR until cainjector injects the webhook CA bundles
Wait for Operator Mutating Webhook CA Bundle:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_object_ready(
        apiVersion=admissionregistration.k8s.io/v1,
        kind=MutatingWebhookConfiguration,
        name=metalk8s-registry-operator-mutating-webhook-configuration)
    - comment: Wait for the metalk8s-registry-operator mutating webhook CA bundle to be injected
    - retry:
        attempts: 30
    - require:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.chart
    - require_in:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.archive
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry

Wait for Operator Validating Webhook CA Bundle:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_object_ready(
        apiVersion=admissionregistration.k8s.io/v1,
        kind=ValidatingWebhookConfiguration,
        name=metalk8s-registry-operator-validating-webhook-configuration)
    - comment: Wait for the metalk8s-registry-operator validating webhook CA bundle to be injected
    - retry:
        attempts: 30
    - require:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.chart
    - require_in:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.archive
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry

# The operator's validating webhook rejects the Registry CR at create time if
# the referenced Issuers / mTLS CA secret do not exist yet, so gate .registry
# on both the target namespace and the certs — not just the readiness wait.
# Additionally, we must wait for the Certificate objects to reach Ready status
# before the Registry CR is deployed, ensuring the ClusterIssuers are backed by
# valid CA certificates.
Registry CR prerequisites in place:
  test.nop:
    - require:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.archive
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry-namespace
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry-certs.registry
      - test: Wait for CA Certificate
      - test: Wait for mTLS CA Certificate
    - require_in:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry

Wait for the Registry to be Ready:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_object_ready(
        apiVersion='metalk8s.scality.com/v1alpha1', kind=Registry,
        name="main", namespace="metalk8s-registry")
    - comment: Wait for metalk8s-registry to be Ready
    - retry:
        attempts: 30
    - require:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry

# The Registry is Ready once every node holds its containerd mirror
# configuration: whatever is not in a boot cache can now come from it.
Wait for the MetalK8s archive to be replicated:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_object_ready(
        apiVersion='metalk8s.scality.com/v1alpha1', kind=SolutionArchive,
        name="{{ saltenv }}")
    - comment: Wait for every registry node to serve the MetalK8s archive
    - retry:
        attempts: 30
    - require:
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.archive
      - test: Wait for the Registry to be Ready

# On a fresh cluster, registry.sls disables GC until the SolutionArchive is
# replicated, so we need to re-enable it once the archive is replicated.
Enable GC on the Registry:
  metalk8s_kubernetes.object_updated:
    - name: main
    - kind: Registry
    - apiVersion: metalk8s.scality.com/v1alpha1
    # Keep in sync with registry.sls
    - patch:
        spec:
          agent:
            garbageCollector:
              disable: false
    - content_type: application/merge-patch+json
    - require:
      - test: Wait for the MetalK8s archive to be replicated
      - sls: metalk8s.addons.metalk8s-registry-operator.deployed.registry
