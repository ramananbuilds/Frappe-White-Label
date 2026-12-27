# Deployment and Rollback

## Current live production deployment

- **Production commits**:
  - `Frappe-White-Label`: `bbc7846fe2cffd1da64610803be902308d49338e`
  - `bizsmith-image`: `d97aafa45f81dc0b2e7bf6611ebc5f45e7b4db37` (CI workflow dispatch enhanced in `4a23b85` `[skip ci]`)
- **GitHub Actions run**: `https://github.com/ramananbuilds/bizsmith-image/actions/runs/52180500472`
- **Live GHCR digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:ace0c12ee70c3a993ca97531e8aef67736a646b1bff5da7d52a8687734d3de6b`
- **No-agency staging digest**: `ghcr.io/ramananbuilds/bizsmith@sha256:2b55dab5c4113d76c6de741dde32807cbf2f4d00f54f430552cf009300a88391` (`run 52180846972`)
- **Previous rollback tag on VM**: `bizsmith-rollback:pre-final` (`sha256:b7eb682ddef590f709e4e7b70179c3bb41ae9f186655772bc284a6ffe3bf36ac`)
- **Older removed local tags** (to free `/dev/sdb` space for staging; still recorded here):
  - `sha256:7fc3a5fb2ec15d8e50a5474223180c26eb263760ab0cbff1bed07d3c97882e99` (`pre-reg-fix`)
  - `sha256:62a4bb9791c90f58da0d3dabdbdd9bdb7eb4285cc52b2f7e00637350a0aa8e73` (`pre-wl-fix`)

## Backups preserved on VM

- `<home>/bizsmith-backups/20261227T201006Z/` (original pre-cleanup DB/files, `branding-rollback.json`, `cleanup-diff.json`, `common_site_config.before.json`, `docker-compose.before-socketio.yaml`)
- `<home>/bizsmith-backups/20261228T035052Z-pre-final/` (fresh DB, public/private files, and `site_config_backup.json` used for isolated staging verification)

## Socket.IO persistence (CRITICAL for Coolify UI redeploys)

Because the Coolify control plane is external to the application VM, any redeploy triggered from the Coolify UI regenerates `/data/coolify/applications/<coolify-app-uuid>/docker-compose.yaml`.

### Already persisted on the VM host (survives Coolify redeploys)
- `sites/common_site_config.json` (in persistent `sites` volume): `webserver_host: "backend"`, `webserver_port: 8000`.
- `/data/coolify/proxy/dynamic/bizsmith-socketio.yml` (Traefik dynamic file provider, watched automatically): defines reusable middleware `bizsmith-xfp-https` setting `X-Forwarded-Proto: "https"`.

### Must also be mirrored in the Coolify UI compose definition
1. **`configurator` command**: keep `bench set-config -g webserver_host backend; bench set-config -gp webserver_port 8000;`.
2. **`frontend` environment**: set `TRUST_UPSTREAM_FORWARDED_PROTO: 'on'`.
3. **`frontend` Traefik labels** (for the HTTP router behind Cloudflare Tunnel): reference `bizsmith-xfp-https@file` (or keep the inline `*-xfp` middleware) in the router's `middlewares=` list.

## Rollback steps

```bash
# 1. Repoint tag to previous verified digest
sudo docker tag bizsmith-rollback:pre-final ghcr.io/ramananbuilds/bizsmith:v16

# 2. Recreate app containers (preserving db/redis/volumes)
sudo docker compose -p <coolify-app-uuid> \
  -f /data/coolify/applications/<coolify-app-uuid>/docker-compose.yaml \
  --env-file /data/coolify/applications/<coolify-app-uuid>/.env \
  up -d --no-deps --force-recreate --pull never \
  backend frontend websocket queue-short queue-long scheduler
```

To revert the legacy DB branding cleanup, restore `branding-rollback.json` from `<home>/bizsmith-backups/20261227T201006Z/` and run `bench --site <site> clear-cache`.
