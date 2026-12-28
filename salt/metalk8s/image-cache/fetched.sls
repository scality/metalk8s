{%- from "metalk8s/map.jinja" import image_cache with context %}
{%- from "metalk8s/map.jinja" import kubelet with context %}
{%- from "metalk8s/map.jinja" import metalk8s with context %}
{%- from "metalk8s/image-cache/variants.jinja" import image_cache_variants, node_variants with context %}

{#- Fills the image cache of a node upgraded from 134.0 with every variant its
    roles call for, before any Pod of this version is scheduled on it.

    The cluster registry does not serve anything yet, see
    `orchestrate/upgrade/pre.sls`: the boot cache tarballs come from the
    repositories, which read them from the ISO. A new node pulls its cache from
    the registry instead, see `pulled.sls`.

    Ordering this against the kubelet is left to the caller, so that this SLS
    stays applicable on its own. #}

{%- if kubelet.container_engine == 'containerd' %}

{%- if not node_variants %}
  {{ raise('No boot cache variant for ' ~ grains.id ~ ': the pillar does not list this node') }}
{%- endif %}

{%- set endpoints = metalk8s.endpoints.repositories %}
{%- if not endpoints | is_list %}
  {%- set endpoints = [endpoints] %}
{%- endif %}
{%- set ready = [] %}
{%- for endpoint in endpoints if endpoint.get('ready', True) %}
  {%- do ready.append(endpoint) %}
{%- endfor %}
{%- if not ready %}
  {{ raise('No Ready repositories endpoint available') }}
{%- endif %}
{%- set endpoint = ready | first %}
{%- set base_url = 'http://' ~ endpoint.ip ~ ':' ~ endpoint.ports.http
                   ~ '/' ~ saltenv ~ '/boot-cache' %}
{#- Root only: anyone able to write there could swap a tarball. #}
{%- set download_directory = '/var/lib/metalk8s/boot-cache' %}

include:
  - .installed

Create the boot cache download directory:
  file.directory:
    - name: {{ download_directory }}
    - user: root
    - group: root
    - mode: '0700'
    - makedirs: true

{%- set previous = {} %}
{%- for variant in node_variants %}
  {%- set resource = image_cache_variants[variant] %}
  {%- set file_name = resource.image_name ~ '-' ~ resource.image_version ~ '.tar' %}
  {%- set archive = download_directory ~ '/' ~ file_name %}

Download the {{ variant }} boot cache from the repositories:
  cmd.run:
    - name: >-
        curl --fail --silent --show-error --noproxy '*' --retry 5
        --retry-connrefused --connect-timeout 10 --speed-time 60
        --output {{ archive }} {{ base_url }}/{{ file_name }}
    # NOTE: `imagecachectl` writes this file last, once the directory holds
    # every archive: a resumed upgrade does not download it again.
    - unless: test -f {{ image_cache.directory }}/{{ resource.name }}/.image-cache-agent.json
    - require:
      - file: Create the boot cache download directory
  {%- if previous.removed is defined %}
      # NOTE: One tarball on the disk at a time.
      - file: {{ previous.removed }}
  {%- endif %}

Import the fetched {{ variant }} boot cache:
  metalk8s_image_cache.imported:
    # NOTE: The name of the ImageCache resource that later owns this
    # directory, so that the agent adopts it.
    - name: {{ resource.name }}
    - source: {{ archive }}
    - cache_path: {{ image_cache.directory }}
    - require:
      - file: Create the image cache directory
      - metalk8s_package_manager: Install imagecachectl
    - onchanges:
      - cmd: Download the {{ variant }} boot cache from the repositories

Remove the downloaded {{ variant }} boot cache:
  file.absent:
    - name: {{ archive }}
    - require:
      - metalk8s_image_cache: Import the fetched {{ variant }} boot cache

  {%- do previous.update(removed='Remove the downloaded ' ~ variant ~ ' boot cache') %}
{%- endfor %}

Import the fetched boot cache archives into containerd:
  module.run:
    # NOTE: Not only on changes: a resumed upgrade may find every cache filled
    # by a run that stopped before this import. Applied once per node and
    # upgrade, see `orchestrate/upgrade/pre.sls`. A restart and not a start,
    # see `provisioned.sls` for why.
    - service.restart:
      - name: containerd-image-preload.service
    - require:
      - service: Ensure containerd image preload timer running
{%- for variant in node_variants %}
      - metalk8s_image_cache: Import the fetched {{ variant }} boot cache
{%- endfor %}

{%- else %}

No image cache to fetch:
  test.succeed_without_changes

{%- endif %}
