# Deployment

- Image: `recallmind-social:1.2.1`
- Container port: `3004`
- Runtime user: `node` (UID 1000)

The image contains the API, migrations, and health check. PostgreSQL, LiveKit,
certificates, and credentials are supplied by the deployment environment.

## From source

```powershell
docker compose build
docker compose run --rm social-service node scripts/migrate.js
docker compose up -d
```

Run migrations once before starting multiple replicas. `AUTO_MIGRATE=true` is available
for a single-instance setup. The SQL files are applied in filename order.

## From an image archive

```powershell
docker load -i recallmind-social-1.2.1.tar.gz
```

Prepare `backend.env` with the database URL, RS256 settings, and optional media settings.
Mount the accounts-service public key at the configured path:

```powershell
docker run -d --name recallmind-social --env-file backend.env --mount type=bind,source=C:\keys\accounts-public.pem,target=/run/accounts/public_key.pem,readonly -p 127.0.0.1:4004:3004 recallmind-social:1.2.1
```

The Compose file handles this mount when running from the repository. Private signing
keys stay with accounts-service. Credentials belong in an untracked environment file
or the deployment platform's secret store.

## HTTPS

Terminate HTTPS at a trusted reverse proxy, or enable native TLS with these settings:

```text
TLS_CERT_FILE=/run/tls/fullchain.pem
TLS_KEY_FILE=/run/tls/privkey.pem
TLS_SERVER_NAME=social.example.com
```

Mount the certificate directory read-only at `/run/tls`. The certificate and key must
be readable by UID 1000. Native HTTPS requires TLS 1.2 or newer and sets HSTS.

The health check verifies the certificate chain and `TLS_SERVER_NAME`. For a private
test CA, set `TLS_CA_FILE` to its mounted certificate; otherwise the runtime uses its
normal trusted roots. A public certificate requires a domain controlled by the team.

## Gateway integration

The service listens directly on `/friends`, `/groups`, `/teach-back`, and `/call`.
`integration/apisix/social-route.json` provides an optional `/social/*` route with
prefix stripping and WebSocket support. The gateway owner registers that route.

To attach only this service to an existing gateway network:

```powershell
$env:APISIX_NETWORK_NAME = 'api-gateway_apisix'
docker compose -f compose.yaml -f integration/apisix/compose.network.yaml up -d
```

That override trusts one proxy hop. Keep direct host access on loopback and use the
correct network name for the deployment. Gateway files are managed separately.

## Operations

- `/health` reports process liveness; `/ready` checks the database.
- API errors are JSON. The service does not log tokens, request bodies, or connection strings.
- SIGTERM and SIGINT close socket sessions and the database pool.
- Multiple replicas need a shared Socket.IO adapter and coordinated rate limiting.
- LiveKit is a separate media server. The social API authorizes participants and issues room-scoped tokens.
