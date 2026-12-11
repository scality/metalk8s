{#- The ISO of this version, which the bootstrap copied to the archives
    directory of the registry node agents. An agent deletes any archive no
    NodeSolutionArchive claims, and the operator creates those once both this
    and the Registry exist: create it first, so the claim comes as early as
    the agents do. #}
{%- set version = saltenv | replace("metalk8s-", "", 1) %}

Declare the SolutionArchive of MetalK8s {{ version }}:
  metalk8s_kubernetes.object_present:
    - name: salt://metalk8s/archives/files/solution-archive.yaml.j2
    - template: jinja
    - defaults:
        version: "{{ version }}"
