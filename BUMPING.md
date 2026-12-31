# Bumping MetalK8s dependencies

Here is a short list of chart and component bumps and how to perform them

## Charts

### fluent-bit

```
CHART_NAME=fluent-bit
REPO_NAME=fluent
REPO_URL=https://fluent.github.io/helm-charts
```

NB: `charts/fluent-bit.yaml` pins `image.tag` to a newer Fluent Bit than the
chart's; drop it once the chart ships that version.

### cert-manager

```
CHART_NAME=cert-manager
REPO_NAME=jetstack
REPO_URL=https://charts.jetstack.io
```

### dex

```
CHART_NAME=dex
REPO_NAME=dex
REPO_URL=https://charts.dexidp.io
```

Before generating the sls, the chart file `charts/dex/templates/ingress.yaml` needs
to be patched as so (after line 3):

```
{{- $svcPort := .Values.service.ports.http.port -}}
# add these 3 lines
{{- if .Values.https.enabled -}}
  {{- $svcPort = .Values.service.ports.https.port -}}
{{- end }}
```
(cf. [opened issue](https://github.com/dexidp/helm-charts/issues/15))

### loki

```
CHART_NAME=loki
REPO_NAME=grafana
REPO_URL=https://grafana.github.io/helm-charts
```

### ingress-nginx

```
CHART_NAME=ingress-nginx
REPO_NAME=ingress-nginx
REPO_URL=https://kubernetes.github.io/ingress-nginx
```

set `$VERSION` with the appropriate value.

run

```
curl https://raw.githubusercontent.com/kubernetes/ingress-nginx/refs/tags/controller-$VERSION/deploy/grafana/dashboards/nginx.json \
  -Lo salt/metalk8s/addons/nginx-ingress/deployed/files/ingress-nginx.json
curl https://raw.githubusercontent.com/kubernetes/ingress-nginx/refs/tags/controller-$VERSION/deploy/grafana/dashboards/request-handling-performance.json \
  -Lo salt/metalk8s/addons/nginx-ingress/deployed/files/ingress-nginx-performance.json
```

### prometheus-adapter

```
CHART_NAME=prometheus-adapter
REPO_NAME=prometheus-community
REPO_URL=https://prometheus-community.github.io/helm-charts
```

### kube-prometheus-stack

```
CHART_NAME=kube-prometheus-stack
REPO_NAME=prometheus-community
REPO_URL=https://prometheus-community.github.io/helm-charts
```

NB: thanos chart is updated at the same time. The Thanos version follows
`prometheusOperator.thanosImage` in this chart, and is pinned by hand twice to
match: in `charts/thanos.yaml` (`image`), whose chart defaults to a Bitnami
image, and in `charts/kube-prometheus-stack.yaml`
(`prometheus.prometheusSpec.thanos.image`), which keeps the Thanos sidecar on.

After the first failed build, rules.json and alerting_rules.json from
`$ARTIFACTS_URL/alert_rules` and place them in `tools/rule_extractor` folder.

If the chart adds or removes Grafana dashboards, update
`tests/post/steps/files/grafana_dashboard_uids.json` (title and `uid` of each
dashboard), otherwise the post-install tests fail.

**k8s-sidecar cross-dependency**: kube-prometheus-stack bundles `k8s-sidecar`
(the Grafana sidecar for dashboard/datasource discovery). The Loki chart also
uses `k8s-sidecar`, but its image is **explicitly pinned** in
`charts/loki.yaml` under `sidecar.image` (registry and tag). When the sidecar
version changes as part of a kube-prometheus-stack bump, you must also:
1. Update the `tag:` value in `charts/loki.yaml` to match.
2. Regenerate the Loki Salt state: `./doit.sh codegen:chart_loki`

Otherwise `TestManifestImages` fails: the old sidecar image is no longer on
the ISO.

### thanos

```
CHART_NAME=thanos
REPO_NAME=bitnami
REPO_URL=https://charts.bitnami.com/bitnami
```

### node-problem-detector

```
CHART_NAME=node-problem-detector
CHART_REPOSITORY=oci://ghcr.io/deliveryhero/helm-charts
```

NB: this chart is fetched from an OCI registry instead of a classic helm repo:
```helm pull $CHART_REPOSITORY/$CHART_NAME --version <version> -d charts --untar```

### General Outline

All charts are in the `charts/` directory, they are usually represented
in one file and one directory:

 - `$CHART_NAME/` contains the untouched chart files fetched using helm.
 - `$CHART_NAME.yaml` our personalized helm values file.

In order to Bump this chart, one has to:

 - remove the current chart files:
   ```rm -rf charts/$CHART_NAME/```
 - add the chart's repo using helm:
   ```helm repo add $REPO_NAME $REPO_URL && helm repo update```
 - fetch the repo again:
   ```helm fetch -d charts --untar $REPO_NAME/$CHART_NAME```
 - make any necessary patches to the chart (chart-specific).

## Images

A few tips to bump image versions and SHAs:

 - charts render their default images, and kustomizations set theirs in
   `images` (`newName`, `newTag`): `buildchain/buildchain/versions.py` must
   declare each of them with the same tag, and the same digest when a chart
   pins one (ingress-nginx). After regenerating the SLS,
   `tox -e unit-tests-buildchain` (`TestManifestImages`) fails on any image the
   ISO does not serve.
 - the registry operator runs static-oci-registry, the registry node agent
   and file-reflector with the images it defaults to, in
   `api/v1alpha1/registry_types.go`: when bumping the operator, give these
   three the same tags in `versions.py`. No manifest names them, so
   `TestManifestImages` cannot catch a mismatch.
 - bumps are done in the file `buildchain/buildchain/versions.py`.
 - the registry and path of an image are in `IMGS_PER_REPOSITORY` (and
   `REMOTE_NAMES`) in `buildchain/buildchain/versions.py`: they must be the
   ones the chart or kustomization names.
 - when the registry is known, the SHA for the new version can be fetched:
   ```gcrane digest $registry/$image:$tag```
 - every pulled image needs its digest: the build pulls images by digest only,
   so an upstream re-push of the tag does not change what ships. Use the digest
   `gcrane digest` prints without `--platform`, the one of the multi-arch index.
 - CI checks that the tag of each image whose pin changed points to its digest.
   To run the check locally, against the development branch:
   ```./doit.sh check_image_pins --base origin/development/<version>```
   Without `--base`, it checks every image.

## Kubebuilder and Go version

This guide is applied for both `metalk8s-operator` and `storage-operator`.

### Prerequisites

- `go`, `curl`, and `patch` in `PATH`.
- `pyyaml` Python package: `pip install pyyaml`
- `GITHUB_TOKEN` (optional): raises the GitHub API rate limit from 60 to 5000
  req/hour. Set via `export GITHUB_TOKEN=<token>`.

### Updating the versions

Target versions are pinned in `tools/upgrade-kubebuilder/<name>/config.yaml`:

```yaml
kubebuilder_version: v4.16.0     # target Kubebuilder release
copyright_year: 2026             # year written in the license headers
go_toolchain: go1.27.4           # pin Go toolchain (for GOTOOLCHAIN)
k8s_libs: v0.36.5                # pin k8s.io libs version
# Optional: pins applied on top of the scaffold, needed when go_toolchain
# or k8s_libs differs from what Kubebuilder scaffolds (newer or older).
# controller_runtime: v0.24.1    # pin sigs.k8s.io/controller-runtime
# controller_tools: v0.21.0      # pin CONTROLLER_TOOLS_VERSION in the Makefile
golangci_lint: v2.14.0           # pin GOLANGCI_LINT_VERSION and .custom-gcl.yml
logtools: v0.11.0                # pin the logcheck plugin in .custom-gcl.yml
```

Kubebuilder writes the current year in the license headers. The script
replaces it with `copyright_year`, and sets the Makefile `YEAR` used by
`make generate` to it, so the scaffold, the generated code and the patches
do not change every January.

The Dockerfile builder image (`BASE_IMAGE`) follows `go_toolchain` (e.g.
`go1.27.4` gives `golang:1.27`). `k8s_libs` pins `k8s.io/api`,
`k8s.io/apimachinery`, `k8s.io/client-go` and `k8s.io/streaming`.

After scaffolding, the script detects the latest available versions (Kubebuilder
from GitHub, Go and k8s.io patches from go.dev / module proxy) and compares with
the pinned values:

- **No pin** in YAML: the detected version is used for this run, the file is
  not changed.
- **Pin matches detected**: all good, no action.
- **Pin is older** than detected: warning printed with the newer version available.
  The pinned value is still used. Update the YAML manually when ready.
- **Pin is newer** than detected (e.g. k8s.io libs pinned past what
  Kubebuilder scaffolds): info message, the pinned value is still used. For
  `go_toolchain` and `k8s_libs`, the latest patch of the pinned minor is
  also looked up, and a warning is printed if it is newer than the pin.

These rules apply to `kubebuilder_version`, `go_toolchain` and `k8s_libs`.
`controller_runtime`, `controller_tools`, `golangci_lint` and `logtools` are not detected:
when pinned, they are applied as is, otherwise the scaffold versions are kept.

Each controller-runtime release requires one k8s.io minor. When `k8s_libs` is
pinned, the script checks that the controller-runtime version (the pinned one,
or the scaffold one) requires the same k8s.io minor, by reading its `go.mod` on
the Go module proxy. On mismatch, a warning is printed: bump
`controller_runtime` along with `k8s_libs`.

Other Go modules have no dedicated key. To bump one past what the scaffold pulls
in, e.g. for a CVE fix, add a `go get <module>@<version>` followed by
`go mod tidy` to `extra_commands`: changing `go.mod` alone, as Dependabot does,
fails the `check_upgrade_*` CI jobs. Remove the pin once the scaffold brings that
version or a newer one, otherwise `go get` downgrades it.

This is CI-friendly: zero interactive input during reconciliation.

### Running the upgrade

The script processes one operator at a time:

```bash
python3 tools/upgrade-kubebuilder/upgrade.py \
    --operator-dir operator \
    --config-dir tools/upgrade-kubebuilder/operator

python3 tools/upgrade-kubebuilder/upgrade.py \
    --operator-dir storage-operator \
    --config-dir tools/upgrade-kubebuilder/storage-operator
```

Options:

```
--operator-dir    Path to the operator project directory (required)
--config-dir      Path to the upgrade config directory (required)
--skip-backup     Reuse an existing .bak directory (no new backup)
--clean-tools     Remove tool cache after upgrade
--yes, -y         Skip the confirmation prompt
```

### YAML config files

Each operator has a config directory at `tools/upgrade-kubebuilder/<name>/` containing
`config.yaml` and a `patches/` subdirectory. The config fields are:

- **Versions**: `kubebuilder_version`, `go_toolchain` (optional pin), `k8s_libs` (optional pin), `controller_runtime` (optional pin), `controller_tools` (optional pin), `golangci_lint` (optional pin), `logtools` (optional pin)
- **Scaffold**: `repo`, `domain`, `copyright_year`, `apis` (with `group`, `version`, `kind`, `namespaced`). The operator name is derived from the config directory name.
- **Raw copy**: `raw_copy` -- directories or files copied as-is from backup (purely custom code with no scaffold equivalent: `pkg/`, `version/`, `config/metalk8s/`, `salt/`, individual test/helper files)
- **Post-processing**: `extra_commands`

### Patch files

All customizations to scaffold-generated files are stored as GNU unified diff
files in the `patches/` subdirectory. This includes:

- **Dockerfile** and **Makefile** customizations
- **`cmd/main.go`**: the `--webhook-port` help, until controller-runtime v0.25
- **`.dockerignore`**: the buildchain builds the images with docker-py, which
  does not descend into directories excluded by `**`, so the source
  directories are re-included by name. Add any new top-level source directory
  there, or it is missing from the image build
- **CRD type definitions** (`*_types.go`)
- **Controller implementations** (`*_controller.go`)
- **Scaffold test stubs** (`*_controller_test.go`) -- neutralized when incompatible with the delegation pattern

The script applies them with `patch -p1` after scaffolding. If a patch does not
apply cleanly, look for `.rej` files and resolve manually.

Patch files use `__PLACEHOLDER__` tokens for runtime values:

| Placeholder       | Replaced with                | Source     |
| ----------------- | ---------------------------- | ---------- |
| `__GOTOOLCHAIN__` | Detected/pinned Go toolchain | `Makefile` |

New `.patch` files in the patches directory are automatically picked up.

### What to review after the upgrade

1. `git diff` to review all changes
2. `cd <operator> && make test` to run tests
3. Check `config/crd/bases/` for correct CRD scopes
4. Check `config/rbac/role.yaml` for RBAC completeness
5. Check `deploy/manifests.yaml` for correct Jinja templates
6. Remove backup: `rm -rf <operator>.bak/`

## Kubernetes

1. In `buildchain/buildchain/versions.py`, set `K8S_VERSION_MAJOR`,
   `K8S_VERSION_MINOR` and `K8S_VERSION_PATCH`. Nothing else to edit for the
   packages: `kubelet` and `kubectl` are pinned to this version, and the build
   fetches them from the official Kubernetes RPM repository.
2. In the same `buildchain/buildchain/versions.py`, update the digests of the
   control-plane images (`kube-apiserver`, `kube-controller-manager`,
   `kube-scheduler`, `kube-proxy`):
   ```gcrane digest registry.k8s.io/$image:v$K8S_VERSION```
3. Read the changelogs of every minor version crossed, and adapt the salt
   states to removed flags, removed APIs and changed defaults (kubelet, for
   one, does not start with an unknown flag).
4. Check that the `kubectl` commands in `docs/` still work.
5. Regenerate `KUBE_REMOVED_FEATURE_GATES` and `KUBE_LOCKED_FEATURE_GATES` in
   `salt/_runners/metalk8s_checks.py`, which the upgrade prechecks use to
   refuse feature gates the new kube-apiserver no longer accepts. `$FROM` is
   the Kubernetes version of the previous MetalK8s version, and `$K8S_VERSION` is the new one:
   ```
   python3 tools/kube-feature-gates/generate.py $FROM $K8S_VERSION
   ```

## Calico

See [BUMPING_CALICO.md](BUMPING_CALICO.md) for the full Calico bump guide.

## Containerd

The version just needs to be updated in `buildchain/buildchain/versions.py`.

## containerd-image-preload

The package comes from a release of
[image-cache](https://github.com/scality/image-cache), which attaches one RPM
per RedHat release to each of its tags. Bumping it means editing its entry in
`PREBUILT_RPMS`, in `buildchain/buildchain/versions.py`:

- `tag`, the release to fetch. The RPM version follows from it, as
  `rpm/build.sh` in image-cache derives it, and so does the version pin every
  node installs.
- every entry of `sha256`, the digest of each package. Read them off the
  release page, or run `sha256sum` on the downloaded packages.

`release` and `arch` default to `1` and `noarch`, which is what the spec ships.
Set them only if a package ever moves off those.

The build stops if a digest is missing or does not match, and names the release
it expected. A stale digest cannot ship the wrong package.

The asset name is derived from the tag, the way `rpm/build.sh` in image-cache
derives the RPM version. A prerelease tag such as `v0.2.0-rc1` builds
`0.2.0~rc1`, and GitHub replaces the tilde with a dot in the name it serves the
asset under, which the download accounts for. The package keeps the name RPM
gave it once on disk, tilde included.

## Update the sls state

 - git add changes because codegen need to list them.
 - generate the sls state from the chart:
   ```./doit.sh codegen:chart_$CHART_NAME```
 - or from the kustomization:
   ```./doit.sh codegen:kustomize_$NAME```
