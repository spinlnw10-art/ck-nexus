# Access-token fail-closed migration (2026-11-29)

## What changed

Network exposure is now decided by the bind address, not by `CKNEXUS_ENVIRONMENT`.

| Condition | Before | After |
| --- | --- | --- |
| `CKNEXUS_HOST` is not loopback (`0.0.0.0`, `::`, LAN IP, hostname) and no real `CKNEXUS_ACCESS_TOKEN` | Started; protected routes open in every non-production environment | **Startup refused** (exit 1) in every environment |
| `CKNEXUS_ACCESS_TOKEN` is a placeholder (`CHANGE_ME…`, `replace-with-…`, `<…>`, `placeholder`) | Accepted as a real bearer token outside production | **Startup refused** in every environment |
| `CKNEXUS_ENVIRONMENT` is not one of `development`, `test`, `staging`, `production` | Treated as non-production (no checks) | **Startup refused** |
| Loopback bind with no token | Protected routes open to any peer | **401 by default**; tokenless local development requires explicit `CKNEXUS_ALLOW_TOKENLESS_LOOPBACK=true` and is restricted to `development`/`test` on loopback |
| Production | Token and integration secrets required | Unchanged (still required) |

`/api/control/*` (unified control) now uses the same guard as `/api/*`.
`start_full_system_demo.sh` now binds `${CKNEXUS_HOST:-127.0.0.1}` instead of `0.0.0.0`.

## Reverse-proxy requirement

A loopback bind is safe without an access token only for direct local development
where the application is not published through a reverse proxy, tunnel, ingress,
port-forwarder, or other network-facing frontend. A same-host reverse proxy connects
to the application over loopback, so the application otherwise sees the proxy as a
loopback peer rather than the original Internet client.

**Every network-facing reverse-proxy deployment must configure a real
`CKNEXUS_ACCESS_TOKEN`**, even when the upstream application binds to
`127.0.0.1`. The proxy must attach that bearer token to upstream requests and must
not expose an unauthenticated route to the application. The guard additionally rejects
tokenless requests carrying common forwarding headers (`Forwarded`,
`X-Forwarded-For`, `X-Forwarded-Host`, `X-Forwarded-Proto`,
`X-Forwarded-Port`, or `X-Real-IP`); this is defence in depth, not a substitute
for configuring the token because proxy header behavior varies.

## Deployment impact

* `docker run` of the image without `CKNEXUS_ACCESS_TOKEN` now exits at startup, because
  the Dockerfile sets `CKNEXUS_HOST=0.0.0.0`. This is intended.
* `docker-compose.p0.yml` and `docker-compose.prod.yml` already require the token
  (`${CKNEXUS_ACCESS_TOKEN:?…}`); they keep working once the token is a real secret.
* Copying `.env.p0.example` (`replace-with-long-random-token`) or `.env.prod.example`
  (`CHANGE_ME_RANDOM`) without editing the token now fails at startup instead of running
  with a guessable token.
* Local development on `127.0.0.1` without a token is opt-in only: set `CKNEXUS_ALLOW_TOKENLESS_LOOPBACK=true` in a private development environment. The setting is rejected for `staging`, `production`, and non-loopback binds. Leave it unset for every network-facing deployment, including same-host reverse proxies, tunnels, ingress, and port-forwarders. This removes reliance on proxy forwarding headers being preserved.

## Safe configuration example

```dotenv
CKNEXUS_ENVIRONMENT=staging
CKNEXUS_HOST=0.0.0.0              # only inside a container behind a reverse proxy
CKNEXUS_ACCESS_TOKEN=<generate: python -c "import secrets; print(secrets.token_urlsafe(48))">
# Do not set CKNEXUS_ALLOW_TOKENLESS_LOOPBACK in network-facing deployments.
```

Never commit the generated value.

## Rollback

Revert the commit that introduced `creator_app/access_guard.py`. No data or schema
migration is involved.
