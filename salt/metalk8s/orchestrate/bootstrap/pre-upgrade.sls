Refresh CA minion:
  salt.state:
    - sls:
      - metalk8s.roles.ca
    - tgt: {{ pillar.metalk8s.ca.minion }}
    - saltenv: {{ saltenv }}
    - sync_mods: all

# The repositories Pod and the Salt master restart below on images of this
# version, which no registry serves yet: like a fresh install, the bootstrap
# node takes them from the ISO. This also mounts the ISO where the registry
# node agent serves it from.
Fill the image cache of the bootstrap node from the ISO:
  salt.state:
    - sls:
      - metalk8s.image-cache.provisioned
    - tgt: {{ salt['metalk8s.minions_by_role']('bootstrap') | first }}
    - saltenv: {{ saltenv }}
    - timeout: 300
    - require:
      - salt: Refresh CA minion

# Not only when the cache changed: a resumed upgrade may find it filled by a
# run that stopped before importing it into containerd.
Import the image cache of the bootstrap node:
  salt.function:
    - name: service.restart
    - tgt: {{ salt['metalk8s.minions_by_role']('bootstrap') | first }}
    - arg:
      - containerd-image-preload.service
    - timeout: 300
    - require:
      - salt: Fill the image cache of the bootstrap node from the ISO

Prepare for Salt Master upgrade:
  salt.state:
    - sls:
      - metalk8s.salt.master.certs
      - metalk8s.salt.master.kubeconfig
      - metalk8s.kubernetes.apiserver-proxy
      - metalk8s.repo.installed
    - tgt: {{ salt['metalk8s.minions_by_role']('bootstrap') | first }}
    - saltenv: {{ saltenv }}
    - sync_mods: all
    - require:
      - salt: Import the image cache of the bootstrap node

Wait for an API server to be available through local proxy:
  http.wait_for_successful_query:
    - name: https://127.0.0.1:7443/healthz
    - match: 'ok'
    - status: 200
    - verify_ssl: false
    - request_interval: 1
    - require:
      - salt: Prepare for Salt Master upgrade
