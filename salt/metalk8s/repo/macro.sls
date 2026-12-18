{%- from "metalk8s/map.jinja" import metalk8s with context %}
{%- from "metalk8s/map.jinja" import repo with context %}

{#- Nodes refer to an image by its upstream name, registry host included:
    containerd resolves every registry through the cluster registry mirror,
    which serves the images of the ISO under that name. #}
{%- macro build_image_name(name='') -%}
    {%- set image_info = repo.images.get(name, {}) -%}
    {%- if not image_info -%}
{{ raise('Missing version information about image "' ~ name ~ '"') }}
    {%- endif -%}
{{ image_info.image }}:{{ image_info.version }}
{%- endmacro -%}
