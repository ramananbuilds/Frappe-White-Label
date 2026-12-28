# Deployment and Rollback

## Current live production deployment

- **`Frappe-White-Label` (`main`)**:
  - Live image code commit: `98cace0113781bea82da48ae8a981927de62495e`
  - CI-verified head commit: `95f986e` ([run 52195070220](https://github.com/ramananbuilds/Frappe-White-Label/actions/runs/52195070220), green)
- **`bizsmith-image` (`main`)**: `2817f900d18cc25d3e45ebf3b9b1eba637b76b8a` (default `INCLUDE_AGENCY_CORE=false`)
- **Production GH Actions run**: [run 52194239881](https://github.com/ramananbuilds/bizsmith-image/actions/runs/52194239881) (success, 21m13s)
- **Live GHCR digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:4d0fc46853d93517a19331425311aba19eb06839cc3df8f89374dd59c53fa992`
- **Rollback tag on VM**: `bizsmith-rollback:pre-agency-retirement` (`sha256:ace0c12ee70c3a993ca97531e8aef67736a646b1bff5da7d52a8687734d3de6b`, WITH `agency_core`)

## Backups preserved on VM

- `<home>/bizsmith-backups/20261227T233904Z-pre-agency-retirement/` (DB, public/private files, `site_config_backup.json` with `encryption_key`, `common_site_config.json`, `docker-compose.yaml`)
- `<home>/bizsmith-backups/20261227T201006Z/` (original branding cleanup rollback records)

## Coolify persistence status

- **Persisted on VM host**: `sites/common_site_config.json` (`webserver_host: "backend"`, `webserver_port: 8000`) and Traefik dynamic middleware `/data/coolify/proxy/dynamic/bizsmith-socketio.yml` (`bizsmith-xfp-https`).
- **Action required in external Coolify control plane** (no API/UI access available from this environment): mirror these three settings into the Coolify compose definition so UI-triggered redeploys preserve Socket.IO and restrict forwarded-header trust strictly to the proxy chain:
  1. `configurator`: `bench set-config -g webserver_host backend; bench set-config -gp webserver_port 8000;`
  2. `frontend` env: `TRUST_UPSTREAM_FORWARDED_PROTO: 'on'`
  3. `frontend` HTTP router labels: attach `bizsmith-xfp-https@file` (and configure Cloudflare/proxy trusted IPs if using direct ingress).

## Rollback procedure

```bash
# 1. Restore pre-retirement DB backup if reverting agency_core removal
# 2. Repoint tag to rollback image
sudo docker tag bizsmith-rollback:pre-agency-retirement ghcr.io/ramananbuilds/bizsmith:v16
# 3. Recreate app containers (preserving db/redis/volumes)
sudo docker compose -p <coolify-app-uuid> \
  -f /data/coolify/applications/<coolify-app-uuid>/docker-compose.yaml \
  --env-file /data/coolify/applications/<coolify-app-uuid>/.env \
  up -d --no-deps --force-recreate --pull never \
  backend frontend websocket queue-short queue-long scheduler
# 4. Regenerate sites/apps.txt via configurator/exec, clear caches, verify health
```
