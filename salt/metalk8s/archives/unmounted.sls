{# Remove mounted ISOs which were removed from configuration #}
{%- set desired = salt.metalk8s.get_archives() %}
{%- set available = salt.metalk8s.get_mounted_archives() %}
{%- set ns = namespace(found_archives_to_remove=false) %}

{%- for env, archive in available.items() %}
  {%- if env not in desired %}
    {%- set ns.found_archives_to_remove = true %}
    {%- if archive.oci %}

{#- `metalk8s.orchestrate.archives.unclaimed` deleted its SolutionArchive, so
    each agent unmounts the ISO and removes its mount point. Salt only removes
    the copy it made, which no agent claims anymore. #}

      {#- A dry-run deletes nothing, so no agent unmounts anything #}
      {%- if not opts.get("test") %}

Wait for the registry node agent to unmount '{{ archive.path }}':
  file.not_exists:
    - name: {{ archive.path }}
    - retry:
        attempts: 24
        interval: 5
    - require_in:
      - file: Remove '{{ archive.archive }}'

      {%- endif %}

Remove '{{ archive.archive }}':
  file.absent:
    - name: {{ archive.archive }}

    {%- else %}

Unmount '{{ archive.iso }}' from '{{ archive.path }}':
  mount.unmounted:
    - name: {{ archive.path }}
    - device: {{ archive.iso }}
    - persist: true

Remove archive mountpoint '{{ archive.path }}':
  file.absent:
    - name: {{ archive.path }}
    - unless:
      - fun: file.path_exists_glob
        path: {{ archive.path }}/*
    - require:
      - mount: Unmount '{{ archive.iso }}' from '{{ archive.path }}'

Ensure mountpoint '{{ archive.path }}' is empty:
  test.configurable_test_state:
    - changes: false
    - warnings: >-
        Mountpoint '{{ archive.path }}', for the unmounted archive
        '{{ archive.iso }}', is not empty and cannot be removed.
    - onlyif:
      - fun: file.path_exists_glob
        path: {{ archive.path }}/*
    - require:
      - file: Remove archive mountpoint '{{ archive.path }}'

    {%- endif %}
  {%- endif %}
{%- endfor %}

{%- if not ns.found_archives_to_remove %}
No archive to unmount:
  test.nop: []
{%- endif %}
