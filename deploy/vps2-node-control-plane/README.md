# CK-NEXUS Node Control Plane (VPS2)

This is a separately deployed Node.js control-plane service. It is intentionally isolated under `deploy/vps2-node-control-plane/`; it is **not** the Python CK-NEXUS application at the repository root.

## Requirements

- Docker Engine and Docker Compose
- Node.js 24 for local tests (Node.js 22+ is required by the service)
- Traefik v3 with the Docker provider enabled and the `letsencrypt` certificate resolver
- A DNS A/AAAA record for `CKNEXUS_HOST` pointing to the VPS
- HTTPS ingress through Traefik; do not expose the application port publicly

## Configure

1. Copy `.env.example` to `.env`.
2. Set `CKNEXUS_HOST`, `CKNEXUS_ADMIN_EMAIL`, `CKNEXUS_ADMIN_PASSWORD`, and `CKNEXUS_CRON_TOKEN` to unique values.
3. Keep `.env` out of version control.
4. Ensure Traefik can reach the Docker bridge network used by this service.

## Run

```bash
docker compose config -q
docker compose up -d --build
curl --fail --show-error https://$CKNEXUS_HOST/api/health
```

The compose file sets `HTTPS=1`, enables the Traefik HTTPS router, and binds the host port to loopback only. The Secure cookie attribute must remain enabled behind HTTPS.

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
