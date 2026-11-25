# Runbook: Nginx 502 Bad Gateway
- **ID:** RB-001
- **Symptom:** Clients receive HTTP 502 Bad Gateway from Nginx reverse proxy.
- **Common Causes:**
  1. Upstream FastAPI/Docker container crashed or stopped.
  2. Upstream port mismatch between `proxy_pass` and container port.
- **Verification Commands:**
  - `docker ps -a` (check if backend exited)
  - `docker logs <container_id> --tail 50`
  - `ss -tulpn` (verify upstream port is listening)
- **Fix:** Restart the crashed container or align the port in `/etc/nginx/sites-available/default` and run `nginx -t && systemctl reload nginx`.


