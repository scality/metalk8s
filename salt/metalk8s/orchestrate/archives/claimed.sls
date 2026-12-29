{#- A registry node agent deletes any archive file that no NodeSolutionArchive
    claims. Declare each MetalK8s ISO the OCI registry serves, and wait for
    every agent to claim it, before `metalk8s.archives.mounted` copies it to
    their archives directory.

    Rendered on the master, as the minions have no Kubernetes client. The
    master cannot read the ISOs, so iso-manager.sh passes their versions. Not
    run at bootstrap: the SolutionArchive of the bootstrap version is created
    with the Registry. #}
{%- set versions = pillar.orchestrate.versions %}

{%- for version in versions | sort %}

Declare the SolutionArchive of MetalK8s {{ version }}:
  metalk8s_kubernetes.object_present:
    - name: salt://metalk8s/archives/files/solution-archive.yaml.j2
    - template: jinja
    - defaults:
        version: "{{ version }}"

  {#- A dry-run creates nothing for the agents to claim #}
  {%- if not opts.get("test") %}

Wait for the registry node agents to claim MetalK8s {{ version }}:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_solution_archive_claimed(
        name="metalk8s-{{ version }}")
    - comment: Wait for the registry node agents to claim MetalK8s {{ version }}
    - retry:
        attempts: 24
        interval: 5
    - require:
      - metalk8s_kubernetes: Declare the SolutionArchive of MetalK8s {{ version }}

  {%- endif %}
{%- else %}

No archive to claim:
  test.nop: []

{%- endfor %}
