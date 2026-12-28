{#- 134.0 mounted every ISO at `/srv/scality/metalk8s-<version>`, with an fstab
    entry, the ISO it is upgraded to included. The registry node agent serves
    that ISO from its own mount, see `mounted.sls`: once the upgrade
    completed, the old mount goes. A legacy ISO (134.0 and older) keeps its
    mount.

    `upgrade.sh` applies this last, since it runs from that mount: the
    unmount is lazy, and the script reads on from the file it opened. #}

{%- set archives = salt.metalk8s.get_archives().values()
                   | selectattr("iso") | selectattr("oci") | list %}
{%- set fstab = salt.mount.fstab() %}

{%- for archive in archives %}
  {%- set path = "/srv/scality/metalk8s-" ~ archive.version %}
  {#- Salt only removes an entry whose device matches too, and 134.0 wrote the
      path the ISO was added from, not that of its copy. #}
  {%- set device = fstab.get(path, {}).get("device", archive.iso) %}

Remove the fstab entry of '{{ path }}':
  mount.fstab_absent:
    - name: {{ device }}
    - fs_file: {{ path }}

Unmount '{{ path }}':
  cmd.run:
    - name: umount --lazy '{{ path }}'
    - onlyif: mountpoint -q '{{ path }}'
    - require:
      - mount: Remove the fstab entry of '{{ path }}'

Remove the mount point '{{ path }}':
  cmd.run:
    - name: rmdir '{{ path }}'
    - onlyif: test -d '{{ path }}'
    - require:
      - cmd: Unmount '{{ path }}'

{%- endfor %}

{%- if not archives %}

No legacy mount to remove:
  test.nop: []

{%- endif %}
