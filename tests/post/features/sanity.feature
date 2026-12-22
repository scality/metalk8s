@post @ci @local @sanity
Feature: Cluster Sanity Checks
    A set of basic sanity checks to verify a MetalK8s cluster is in good shape.

    Background:
        Given the Kubernetes API is available

    Scenario: List Pods
        Then the 'pods' list should not be empty in the 'kube-system' namespace

    Scenario: Exec in Pods
        Then we can exec 'true' in a pod labeled 'app=salt-master' in the 'kube-system' namespace

    Scenario: Read Pod logs
        Then we can read logs from all containers in a pod labeled 'app=salt-master' in the 'kube-system' namespace

    Scenario Outline: Static Pod runs where expected
        Then the static Pod '<name>' in the '<namespace>' namespace runs on '<role>' nodes

        Examples:
        | namespace   | name                    | role      |
        | kube-system | repositories            | bootstrap |
        | kube-system | salt-master             | bootstrap |
        | kube-system | kube-apiserver          | master    |
        | kube-system | kube-controller-manager | master    |
        | kube-system | kube-scheduler          | master    |
        | kube-system | etcd                    | etcd      |
        | kube-system | apiserver-proxy         | all       |

    Scenario Outline: Deployment has available replicas
        Then the Deployment '<name>' in the '<namespace>' namespace has all desired replicas available

        Examples:
        | namespace                | name                                   |
        | kube-system              | calico-kube-controllers                |
        | kube-system              | coredns                                |
        | kube-system              | metalk8s-operator-controller-manager   |
        | kube-system              | storage-operator-controller-manager    |
        | metalk8s-monitoring      | prometheus-adapter                     |
        | metalk8s-monitoring      | prometheus-operator-grafana            |
        | metalk8s-monitoring      | prometheus-operator-kube-state-metrics |
        | metalk8s-monitoring      | prometheus-operator-operator           |
        | metalk8s-monitoring      | thanos-query                           |
        | metalk8s-monitoring      | node-warden-operator-controller-manager |
        | metalk8s-ui              | metalk8s-ui                            |
        | metalk8s-certs           | cert-manager                           |
        | metalk8s-certs           | cert-manager-cainjector                |
        | metalk8s-certs           | cert-manager-webhook                   |
        | metalk8s-certs           | crl-operator-controller-manager        |
        | metalk8s-registry-system | metalk8s-registry-operator-controller-manager |

    Scenario Outline: DaemonSet has desired Pods ready
        Then the DaemonSet '<name>' in the '<namespace>' namespace has all desired Pods ready

        Examples:
        | namespace                   | name                                         |
        | kube-system                 | calico-node                                  |
        | kube-system                 | kube-proxy                                   |
        | metalk8s-ingress            | ingress-nginx-controller                     |
        | metalk8s-ingress            | ingress-nginx-control-plane-controller       |
        | metalk8s-monitoring         | prometheus-operator-prometheus-node-exporter |
        | metalk8s-monitoring         | node-problem-detector                        |
        | metalk8s-storage-management | disk-management-agent-controller-manager     |
        | metalk8s-image-cache        | image-cache-agent-controller-manager         |
        | metalk8s-registry           | metalk8s-registry-containerd-mirror-sync     |

    # Covers the per-node registry server and node agent StatefulSets
    Scenario: Registry is Ready
        Then the Registry 'main' is Ready

    Scenario: The registry serves the MetalK8s archive
        Then the SolutionArchive of this MetalK8s version is replicated

    Scenario: The MetalK8s ISO is mounted from the registry archives
        Then the MetalK8s ISO is mounted from the registry archives only

    Scenario: No container uses the legacy MetalK8s registry
        Then no container references the legacy MetalK8s registry
        And no container fails to pull its image

    Scenario Outline: Package is installed on every node
        Then the package '<name>' is installed on every node

        Examples:
        | name                     |
        | containerd-image-preload |

    Scenario Outline: Systemd unit is enabled and running on every node
        Then the systemd unit '<name>' is enabled and running on every node

        Examples:
        | name                           |
        | containerd-image-preload.timer |

    Scenario: The worker image cache is filled on every node
        Then every node holds the worker image cache in '/var/lib/image-cache'

    Scenario: Every node is synced to the image caches of its roles
        Then every node is synced to the image caches of its roles

    @volumes_provisioned
    Scenario Outline: StatefulSet has available replicas
        Then the StatefulSet '<name>' in the '<namespace>' namespace has all desired replicas available

        Examples:
        | namespace           | name                                          |
        | metalk8s-monitoring | alertmanager-prometheus-operator-alertmanager |
        | metalk8s-monitoring | prometheus-prometheus-operator-prometheus     |

    # We do a special case for Dex since Dex may not be deployed in every environment
    @authentication
    Scenario: Dex has available replicas
        Then the Deployment 'dex' in the 'metalk8s-auth' namespace has all desired replicas available

    # We do special case for logging components since they may not be deployed in every environment
    @logging
    Scenario: Fluent-bit has available replicas
        Then the DaemonSet 'fluent-bit' in the 'metalk8s-logging' namespace has all desired Pods ready

    @logging @volumes_provisioned
    Scenario: Loki has available replicas
        Then the StatefulSet 'loki' in the 'metalk8s-logging' namespace has all desired replicas available
