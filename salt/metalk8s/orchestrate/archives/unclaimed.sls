{#- Deleting the SolutionArchive of an ISO deletes its NodeSolutionArchives:
    each registry node agent then unmounts the ISO and deletes its copy. The
    deletion is in the foreground, so the SolutionArchive is gone only once
    every agent is done. Delete that of every MetalK8s version no longer
    configured, mounted or not, e.g. after an import that failed before
    mounting it.

    Rendered on the master, as the minions have no Kubernetes client. The
    master cannot read the ISOs, so iso-manager.sh passes the versions of
    those still configured. #}
{%- set configured = pillar.orchestrate.versions %}
{%- set released = salt.metalk8s_kubernetes.list_objects(
      kind="SolutionArchive",
      apiVersion="metalk8s.scality.com/v1alpha1",
    ) | selectattr("spec.name", "equalto", "metalk8s")
      | rejectattr("spec.version", "in", configured) | list %}
{#- `iso-manager.sh` stops earlier when the configuration misses a version
    the cluster runs: this only catches a change since. Unclaim nothing then. #}
{%- set running = salt.metalk8s.get_running_versions() %}
{%- set refused = released | selectattr("spec.version", "in", running)
                  | map(attribute="spec.version") | sort %}

{%- if refused %}
  {%- for version in refused %}

Refuse to unclaim MetalK8s {{ version }}, which the cluster runs:
  test.fail_without_changes:
    - comment: >-
        MetalK8s {{ version }}, which the cluster or one of its nodes runs, is
        no longer in the bootstrap configuration: add its archive back to it.

  {%- endfor %}
{%- else %}
  {%- for archive in released | sort(attribute="spec.version") %}

Delete the SolutionArchive of MetalK8s {{ archive.spec.version }}:
  metalk8s_kubernetes.object_absent:
    - name: {{ archive.metadata.name }}
    - kind: SolutionArchive
    - apiVersion: metalk8s.scality.com/v1alpha1
    - wait:
        attempts: 24
        sleep: 5

  {%- else %}

No archive to unclaim:
  test.nop: []

  {%- endfor %}
{%- endif %}
