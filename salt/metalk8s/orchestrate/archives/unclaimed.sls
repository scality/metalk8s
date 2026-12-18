{#- Deleting the SolutionArchive of an ISO deletes its NodeSolutionArchives:
    each registry node agent then unmounts the ISO and removes its mount
    point, and `metalk8s.archives.unmounted` removes the copy Salt made.

    Rendered on the master, as the minions have no Kubernetes client. The
    master cannot read the ISOs, so iso-manager.sh passes the versions of
    those removed from the configuration. #}
{%- set versions = pillar.orchestrate.versions %}

{%- for version in versions | sort %}

Delete the SolutionArchive of MetalK8s {{ version }}:
  metalk8s_kubernetes.object_absent:
    - name: metalk8s-{{ version }}
    - kind: SolutionArchive
    - apiVersion: metalk8s.scality.com/v1alpha1

{%- else %}

No archive to unclaim:
  test.nop: []

{%- endfor %}
