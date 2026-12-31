#!/bin/bash

# Serve the Kubernetes conformance images from the cluster registry.
# Runs on the CI runner, next to `ssh_config` and the `sonobuoy` binary.

set -euo pipefail

K8S_VERSION=${K8S_VERSION:?}
CRANE_VERSION=${CRANE_VERSION:-0.20.3}
BOOTSTRAP_NODE=${BOOTSTRAP_NODE:-node-1}

# Images that cannot be pulled on purpose, used by no [Conformance] test
UNPULLABLE_IMAGES='^(invalid\.registry\.k8s\.io|gcr\.io/k8s-authenticated-test)/'

ARCHIVE="k8s-conformance-$K8S_VERSION"
ISO_ROOT=$(mktemp -d)
trap 'rm -rf "$ISO_ROOT"' EXIT

install_tools() {
    sudo apt-get -o DPkg::Lock::Timeout=600 update
    sudo apt-get -o DPkg::Lock::Timeout=600 install -y genisoimage jq
    curl --fail --retry 5 --retry-all-errors -Lo crane.tar.gz "https://github.com/google/go-containerregistry/releases/download/v${CRANE_VERSION}/go-containerregistry_Linux_x86_64.tar.gz"
    tar xvf crane.tar.gz crane
}

list_images() {
    local all_images
    all_images=$(./sonobuoy images list --kubernetes-version "v$K8S_VERSION")
    # Two images are listed without a registry host:
    #   - sonobuoy/sonobuoy
    #   - sonobuoy/systemd-logs
    # containerd looks them up under `docker.io/`, so store them under that name
    grep -Ev "$UNPULLABLE_IMAGES" <<< "$all_images" | sed -E 's#^[^./:]+/#docker.io/&#'
}

pull_image() {
    local image=$1 attempts=0
    local layout="$ISO_ROOT/images/${image%:*}"

    until ./crane pull --platform linux/amd64 --format oci --annotate-ref "$image" "$layout"; do
        (( ++attempts < 5 )) || return 1
        sleep 10
    done

    # crane annotates the full reference, the registry looks images up by tag only
    jq '.manifests[].annotations["org.opencontainers.image.ref.name"] |= sub(".*:"; "")' \
        "$layout/index.json" > index.json
    mv index.json "$layout/index.json"
}

build_iso() {
    genisoimage -quiet -rational-rock -full-iso9660-filenames -iso-level 3 \
        -o "$ARCHIVE.iso" "$ISO_ROOT"
    ls -lh "$ARCHIVE.iso"
}

serve_iso() {
    scp -pF ssh_config "$ARCHIVE.iso" "$BOOTSTRAP_NODE:"
    ssh -F ssh_config -o ServerAliveInterval=15 "$BOOTSTRAP_NODE" \
        sudo bash -s -- "$ARCHIVE" "$K8S_VERSION" << 'REMOTE'
set -euo pipefail
archive=$1 version=$2
registry_dir=/srv/scality/metalk8s
export KUBECONFIG=/etc/kubernetes/admin.conf

# The registry deletes any ISO it finds undeclared: declare it before moving it in
kubectl apply -f - << EOF
apiVersion: metalk8s.scality.com/v1alpha1
kind: SolutionArchive
metadata:
  name: $archive
spec:
  name: k8s-conformance
  version: '$version'
EOF
kubectl wait --timeout=2m --for=jsonpath='{.status.nodeSolutionArchives[0]}' "solutionarchive/$archive"
kubectl wait --timeout=2m --for=jsonpath='{.status.initialized}'=true nodesolutionarchives --all

chown 65532:65532 "$archive.iso"
chmod 0644 "$archive.iso"
mv "$archive.iso" "$registry_dir/.staging/"
mv "$registry_dir/.staging/$archive.iso" "$registry_dir/archives/"
kubectl wait --timeout=5m --for=jsonpath='{.status.replicated}'=true "solutionarchive/$archive"
REMOTE
}

install_tools
images=$(list_images)
while read -r image; do
    pull_image "$image"
done <<< "$images"
build_iso
serve_iso
