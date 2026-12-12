# CK-NEXUS Node Control Plane (VPS2)

This is a separately deployed Node.js control-plane service. It is intentionally isolated under `deploy/vps2-node-control-plane/`; it is **not** the Python CK-NEXUS application at the repository root.

## Requirements

- Docker Engine and Docker Compose
- Node.js 24 for local tests (the service needs Node.js 22.5 or newer, because it uses `node:sqlite`)
- Traefik v3 with the Docker provider enabled and the `letsencrypt` certificate resolver
- A DNS A/AAAA record for `CKNEXUS_HOST` pointing to the VPS
- HTTPS ingress through Traefik; do not expose the application port publicly

## Configure

1. Copy `.env.example` to `.env`.
2. Set `CKNEXUS_HOST`, `CKNEXUS_ADMIN_EMAIL` and `CKNEXUS_ADMIN_PASSWORD` to unique values.
3. Set `CKNEXUS_CRON_TOKEN` only if an external cron must call `POST /api/system/tick`. Leave it empty to turn that endpoint off. Send the token in the `x-cknexus-cron` header; the endpoint refuses a token in the query string.
4. Set `CKNEXUS_TRAEFIK_NETWORK` to the name of the existing Traefik network (default `traefik`). The container joins it, so Traefik can reach the backend.
5. Keep `.env` out of version control.

## Run

```bash
docker compose config -q
docker compose up -d --build
set -a; . ./.env; set +a        # load CKNEXUS_HOST into this shell
curl --fail --show-error "https://$CKNEXUS_HOST/api/health"
```

`docker-compose.yml` uses the names of the running host: container `ck-nexus`, image `ck-nexus:2.0.0`, and the existing volume `cknexus_data`. A host that deployed from an older copy of this file has a volume called `cknexus_node_data` instead; copy its data into `cknexus_data` before `up`, or the service starts on an empty database.

The compose file sets `HTTPS=1` and enables the Traefik HTTPS router. It also publishes the application port on `127.0.0.1:8787` **on purpose**: the health and smoke checks in this repository run on the host itself, and a loopback bind is not reachable from the internet. Remove that `ports:` entry if no local check is needed, and keep ingress through Traefik either way. The Secure cookie attribute must remain enabled behind HTTPS.

## Test

```bash
npm test
node --check server.mjs
```

## Safety and scope

- The SQLite database is stored in a named Docker volume.
- Back up the database using a SQLite-consistent snapshot before deployment.
- Verify TLS, health, authentication rejection, CORS rejection, and security headers after deployment.
- This package does not change the root Python application, its deployment, or its release status.
- A successful Node service health check does not establish CK-NEXUS platform-wide production readiness.
