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
