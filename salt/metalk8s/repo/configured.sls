{%- from "metalk8s/map.jinja" import repo with context %}

{%- set archives = salt.metalk8s.get_archives() %}

Generate repositories nginx configuration:
  file.managed:
    - name: {{ salt.file.join(repo.config.directory, repo.config.default) }}
    - source: salt://{{ slspath }}/files/nginx.conf.j2
    - template: jinja
    - user: root
    - group: root
    - mode: '0644'
    - makedirs: true
    - backup: false
    - defaults:
        listening_address: {{ grains.metalk8s.control_plane_ip }}
        listening_port: {{ repo.port }}
        archives: {{ archives | tojson }}
        package_path: /{{ repo.relative_path }}

Deploy common container registry nginx configuration:
  file.managed:
    - name: {{ salt.file.join(repo.config.directory, repo.config.common_registry) }}
    - source: salt://{{ slspath }}/files/metalk8s-registry-common.inc
    - user: root
    - group: root
    - mode: '0644'
    - makedirs: true
    - backup: false

{%- set existing_includes = salt.file.find(
      repo.config.directory,
      type="f",
      regex="99-metalk8s-[0-9].*"
    ) %}

{#- The registry operator serves the images of the other ISOs. A legacy ISO
    (134.0 and older) keeps the registry configuration its own saltenv wrote,
    for the Pods of a cluster upgraded from it, until the ISO is removed.
    NOTE: The `iso-manager.sh` of 134.0 applies this with its own modules,
    which set no `oci`: keep every configured archive then. #}
{%- set legacy_includes = [] %}
{%- for env, archive in archives.items() if not archive.get('oci') %}
  {%- do legacy_includes.append(
        salt.file.join(repo.config.directory, '99-' ~ env ~ '-registry.inc')
      ) %}
{%- endfor %}

{%- for inc in existing_includes if inc not in legacy_includes %}

Remove MetalK8s registry configuration '{{ inc }}':
    file.absent:
      - name: {{ inc }}

{% endfor %}

{%- if not legacy_includes %}

Remove MetalK8s registry variables:
  file.absent:
    - name: {{ salt.file.join(repo.config.directory, repo.config.registry) }}

{%- endif %}
