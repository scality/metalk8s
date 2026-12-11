{#- A registry node agent deletes any archive file that no NodeSolutionArchive
    claims. Declare each MetalK8s ISO the OCI registry serves, and wait for
    every agent to claim it, before `metalk8s.archives.mounted` copies it to
    their archives directory.

    Needs the Kubernetes API, so not run at bootstrap: the SolutionArchive of
    the bootstrap version is created with the Registry. #}
{%- set archives = salt.metalk8s.get_archives() %}
{%- set ns = namespace(claimed=false) %}

{%- for env, archive in archives.items() | sort(attribute='0') %}
  {%- if archive.iso and archive.oci %}
    {%- set ns.claimed = true %}

Declare the SolutionArchive of '{{ archive.iso }}':
  metalk8s_kubernetes.object_present:
    - name: {{ env }}
    - manifest:
        apiVersion: metalk8s.scality.com/v1alpha1
        kind: SolutionArchive
        metadata:
          name: {{ env }}
        spec:
          name: metalk8s
          version: "{{ archive.version }}"

Wait for the registry node agents to claim '{{ archive.iso }}':
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_solution_archive_claimed(
        name="{{ env }}")
    - comment: Wait for the registry node agents to claim {{ env }}
    - retry:
        attempts: 24
        interval: 5
    - require:
      - metalk8s_kubernetes: Declare the SolutionArchive of '{{ archive.iso }}'

  {%- endif %}
{%- endfor %}

{%- if not ns.claimed %}
No archive to claim:
  test.nop: []
{%- endif %}
