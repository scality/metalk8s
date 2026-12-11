include:
  - metalk8s.salt.minion.local

{#- The registry node agent takes these archives over once it runs: it checks
    them, mounts them again after a reboot (hence no fstab entry), and deletes
    any file in its archives directory that no NodeSolutionArchive claims. Copy
    through a directory it does not watch, so it never sees a partial file. #}
{%- set staging_dir = "/srv/scality/metalk8s/.staging" %}
{%- set agent_uid = 65532 %}

{%- set archives = salt.metalk8s.get_archives() %}
{#- `iso-manager.sh --add-archive` passes the ISOs it imports, once every
    registry node agent claims them #}
{%- set importing = pillar.metalk8s.get("import") %}
{%- if importing %}
  {%- do archives.update(salt.metalk8s.get_archives(importing)) %}
{%- endif %}
{%- set archives = archives.values() | selectattr("iso") | list %}

{%- for archive in archives | selectattr("oci") %}
  {%- set staging = staging_dir ~ "/" ~ salt.file.basename(archive.archive) %}
  {%- set solution_dir = salt.file.dirname(archive.path) %}

Create the staging directory for '{{ archive.archive }}':
  file.directory:
  - name: {{ staging_dir }}
  - makedirs: true

{#- The agent runs as {{ agent_uid }}, with no right to override file
    permissions: it removes a mount point when it unmounts an archive, so it
    must own the directory holding it, or that archive is never released. #}
Create registry directories for '{{ archive.archive }}':
  file.directory:
  - names:
    - {{ salt.file.dirname(archive.archive) }}
    - {{ salt.file.dirname(solution_dir) }}
    - {{ solution_dir }}
  - user: {{ agent_uid }}
  - group: {{ agent_uid }}
  - makedirs: true
  - require:
    - file: Create the staging directory for '{{ archive.archive }}'

{#- Kept out of the directories above: once mounted, this path is the root of
    the read-only ISO, and setting its owner fails on the next run. The agent
    only needs to own its parent. #}
Create the mount point for '{{ archive.archive }}':
  file.directory:
  - name: {{ archive.path }}
  - require:
    - file: Create registry directories for '{{ archive.archive }}'

{#- Once imported, `metalk8s.get_archives` lists the copy itself as the ISO:
    nothing left to copy. #}
Copy '{{ archive.iso }}' to '{{ archive.archive }}':
  cmd.run:
  - name: >-
      install -m 0644 -o {{ agent_uid }} -g {{ agent_uid }}
      '{{ archive.iso }}' '{{ staging }}'
      && mv -f '{{ staging }}' '{{ archive.archive }}'
  - creates: {{ archive.archive }}
  - require:
    - file: Create registry directories for '{{ archive.archive }}'

{#- Leave an existing mount alone: once the agent has taken the ISO over, its
    loop device no longer matches `device`, and mount.mounted would unmount it
    to mount the ISO its own way. #}
Mount '{{ archive.archive }}' at '{{ archive.path }}':
  mount.mounted:
  - name: {{ archive.path }}
  - device: {{ archive.archive }}
  - fstype: iso9660
  - mkmnt: false
  - opts:
    - ro
  - persist: false
  - match_on:
    - name
  - unless: mountpoint -q '{{ archive.path }}'
  - require:
    - file: Create the mount point for '{{ archive.archive }}'
    - cmd: Copy '{{ archive.iso }}' to '{{ archive.archive }}'

{%- endfor %}

{#- A legacy archive (134.0 and older) stays where its version expects it,
    for its saltenv and for nginx to serve its packages. No agent claims it,
    so fstab mounts it again after a reboot. #}
{%- for archive in archives | rejectattr("oci") %}

Create archive mountpoint '{{ archive.path }}':
  file.directory:
  - name: {{ archive.path }}
  - makedirs: true

Mount '{{ archive.iso }}' at '{{ archive.path }}':
  mount.mounted:
  - name: {{ archive.path }}
  - device: {{ archive.iso }}
  - fstype: iso9660
  - mkmnt: false
  - opts:
    - ro
    - nofail
  - persist: true
  - match_on:
    - name
  - require:
    - file: Create archive mountpoint '{{ archive.path }}'

{%- endfor %}
