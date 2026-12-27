# Deployment & Rollback Runbook

## Deployed Revisions
- `Frappe-White-Label` (`main`): `15d73a554c803537dbe8d192ec33e7be6a2d660d`
- `bizsmith-image` (`main`): `d97aafa45f81dc0b2e7bf6611ebc5f45e7b4db37`
- GitHub Actions run: [52172958988](https://github.com/ramananbuilds/bizsmith-image/actions/runs/52172958988)
- Live image digest: `ghcr.io/ramananbuilds/bizsmith@sha256:b7eb682ddef590f709e4e7b70179c3bb41ae9f186655772bc284a6ffe3bf36ac`

## Rollback Points (on `studio-lite-services`)
- **Previous image tags**:
  - `bizsmith-rollback:pre-reg-fix` → `sha256:7fc3a5fb2ec15d8e50a5474223180c26eb263760ab0cbff1bed07d3c97882e99`
  - `bizsmith-rollback:pre-wl-fix` → `sha256:62a4bb9791c90f58da0d3dabdbdd9bdb7eb4285cc52b2f7e00637350a0aa8e73`
- **Verified backups**:
  - `/home/ramanan182004/bizsmith-backups/20261227T201006Z/` (DB, public/private files, `branding-rollback.json`, `cleanup-diff.json`, `common_site_config.before.json`, `docker-compose.before-socketio.yaml`)
  - Latest pre-deploy bench backup: `20261228_030719-bizsmith_studiolite_in-*` inside site `private/backups/`.

## Coolify UI Persistence Checklist (Important!)
The following live runtime fixes were applied to `/data/coolify/applications/kvnlumtklh4gu6hlm38qc4by/docker-compose.yaml` and `sites/common_site_config.json`. Mirror them into the Coolify UI compose definition so future Coolify-initiated redeploys keep Socket.IO working:
1. **`configurator` command**: append `bench set-config -g webserver_host backend; bench set-config -gp webserver_port 8000;`
2. **`frontend` environment**: add `TRUST_UPSTREAM_FORWARDED_PROTO: "on"`
3. **`frontend` labels**:
   - Add `traefik.http.middlewares.1-kvnlumtklh4gu6hlm38qc4by-xfp.headers.customrequestheaders.X-Forwarded-Proto=https`
   - Append `,1-kvnlumtklh4gu6hlm38qc4by-xfp` to `traefik.http.routers.http-1-kvnlumtklh4gu6hlm38qc4by-frontend-aca3.middlewares`

## Rollback Procedure
```bash
sudo docker tag bizsmith-rollback:pre-reg-fix ghcr.io/ramananbuilds/bizsmith:v16
sudo docker compose -p kvnlumtklh4gu6hlm38qc4by \
  -f /data/coolify/applications/kvnlumtklh4gu6hlm38qc4by/docker-compose.yaml \
  --env-file /data/coolify/applications/kvnlumtklh4gu6hlm38qc4by/.env \
  up -d --no-deps --force-recreate backend frontend queue-short queue-long scheduler websocket
```
To revert branding DB cleanup, restore `branding-rollback.json` from `/home/ramanan182004/bizsmith-backups/20261227T201006Z/` and run `bench --site bizsmith.studiolite.in clear-cache`.
