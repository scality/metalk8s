Ensure kubelet running:
  service.running:
    - name: kubelet
    - enable: True
