# metalk8s

This is a **Kubernetes distribution for long-term on-premises deployments** (Scality's opinionated Kubernetes). It contains:

- **Go Kubernetes operator** (`operator/`) using controller-runtime v0.18, targeting Kubernetes v0.30 — reconcilers, CRDs, RBAC
- **TypeScript/React UI** (`ui/`, `shell-ui/`) using rspack, react-router v7, react-query, `@scality/core-ui`, `@scality/module-federation` — biome for linting (not eslint)
- **Salt states** (`salt/`) for infrastructure and addon management (cert-manager, dex, prometheus-operator, nginx-ingress, etc.)
- **Python buildchain** (`buildchain/`) using doit, and BDD tests (`tests/`) using tox/pytest/behave
- **Helm charts** (`charts/`) and **Kustomize overlays** (`kustomizes/`) for Kubernetes deployments
- Scality internal deps: `@scality/core-ui`, `@scality/module-federation` (npm semver tags), `@kubernetes/client-node` (pinned to a git tag in package.json)

## Adding a Helm-chart-based salt addon

Full checklist -- easy-to-forget items in **bold**:

- Vendor the full chart under `charts/<name>/` and **document its source in `BUMPING.md`** (some upstreams are OCI-only, e.g. deliveryhero: `oci://ghcr.io/deliveryhero/helm-charts`)
- Values overrides in `charts/<name>.yaml` (`__var__(...)` magic strings); render via a `codegen_chart_<name>` task in `buildchain/buildchain/codegen.py` -- never hand-edit the generated `chart.sls`
- Container images: keep the chart's default images, overriding them with plain upstream values only when the ISO ships another one; declare them in `buildchain/buildchain/versions.py` (version + digest, and the source repository in `IMGS_PER_REPOSITORY`), `image.py` (`BOOT_CACHE_VARIANTS` if a node needs it before the registry serves). `TestManifestImages` fails on any image the ISO does not serve
- **List every new salt file in `buildchain/buildchain/salt_tree.py`**, otherwise it does not ship in the ISO
- Include the addon in `salt/metalk8s/deployed/init.sls`
- SLS rendered by orchestrate (master-side) need a `mode: master` case in `salt/tests/unit/formulas/config.yaml`
- **Add the addon's DaemonSet/Deployment to `tests/post/features/sanity.feature`**
- CHANGELOG entry under the in-development release

Salt gotcha: SLS applied via `state.orchestrate` render master-side, where `salt['mine.get']` returns `{}` -- use `salt.saltutil.runner('mine.get', ...)` instead (see `salt/metalk8s/orchestrate/register_etcd.sls`).

## UI modals and forms (`ui/`, `shell-ui/`)

core-ui's `Modal` and `Form` report their outcome in usage telemetry:

- Pass Modal buttons through `actions` (`confirm`, `cancel`, `extra`), never the deprecated `footer`.
- Action labels are constants (a verb or its translation): no resource name, count or user input.
- When a confirm or a submit calls the server, return the call's promise (`return mutateAsync(...)`, not `mutate(...)`; with react-hook-form, from the function given to `handleSubmit`). Don't catch the error without rethrowing it.
- Show progress with `isLoading` on the action, not a "Deleting..." label.
- A confirm or submit that dispatches a Redux saga, or a Formik `handleSubmit`, returns no promise: the modal then only reports `closed` and the form `submitted`, whatever happened. Prefer a mutation for new server calls.
