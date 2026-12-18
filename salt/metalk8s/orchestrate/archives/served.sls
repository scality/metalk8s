{#- The registry serves the images of an ISO once every registry node agent
    has verified it, a minute or so after mounting it. Wait for it, so an
    upgrade can pull them as soon as iso-manager.sh returns.

    Rendered on the master, as the minions have no Kubernetes client. The
    master cannot read the ISOs, so iso-manager.sh passes their versions. #}
{%- set versions = pillar.orchestrate.versions %}

{#- A dry-run imports nothing for the registry to serve #}
{%- if versions and not opts.get("test") %}
  {%- for version in versions | sort %}

Wait for the registry to serve MetalK8s {{ version }}:
  test.configurable_test_state:
    - changes: False
    - result: __slot__:salt:metalk8s_kubernetes.check_object_ready(
        apiVersion=metalk8s.scality.com/v1alpha1, kind=SolutionArchive,
        name="metalk8s-{{ version }}")
    - comment: Wait for every registry node to serve MetalK8s {{ version }}
    - retry:
        attempts: 60
        interval: 5

  {%- endfor %}
{%- else %}

No archive to wait for:
  test.nop: []

{%- endif %}
