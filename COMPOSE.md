# Main Docker Compose setup

Run the root `compose.yaml` to start accounts, content, progress, social, and
PostgreSQL. Each application exposes both HTTP and gRPC. Shared root-context
Dockerfiles in `deploy/` package the application and its `rpc/` contracts.
PostgreSQL keeps separate accounts, progress, and social databases. Content
continues to use Supabase for storage.

## First start in PowerShell

Open Docker Desktop and wait for its engine to run:

```powershell
cd D:\Nanga_naaluperu
Copy-Item .env.example .env
notepad .env
```

Set `LOCAL_DB_PASSWORD` before starting. Use URL-safe characters: letters, digits,
underscores, and hyphens. This stack reads the root `.env`, rather than each
service's `.env` file. Fill in content provider credentials if needed.

If another stack already uses the default ports, change the host ports in `.env`
to unused values, for example HTTP 4101–4104 and gRPC 51051–51054. Update
`ALLOWED_ORIGINS` to your browser clients' actual origins as needed.

```powershell
docker compose config --quiet
docker compose up -d --build --wait
docker compose ps -a
```

`key-init` generates local signing keys on its first run and then exits with code
0. Docker volumes retain these keys for later starts. Accounts mounts the private
and public keys; social mounts only the public key. These local keys are separate
from any keys in `services/accounts-service/keys` and from other Compose projects.
Tokens issued by other stacks are not expected to work with these local keys.
Accounts and progress create their tables on startup; social runs migrations
automatically. Each Python app starts its gRPC listener during HTTP startup
and stops it during shutdown. Progress HTTP and gRPC share one container.

Default local addresses:

| Service | HTTP | gRPC |
| --- | --- | --- |
| Accounts | http://localhost:4001 | localhost:50052 |
| Content | http://localhost:4002 | localhost:50053 |
| Progress (`progress-api`) | http://localhost:4003 | localhost:50051 |
| Social | http://localhost:4004 | localhost:50054 |

Every application has `/health`; social also provides `/ready`. All four gRPC
servers support `grpc.health.v1.Health/Check`. See [GRPC.md](GRPC.md) for methods,
authentication, service-to-service calls, and the integration test command.

Use your configured host ports if changed. Content health can pass without
provider credentials; its AI/storage endpoints still need the provider settings
and the team's Supabase schema. Calls require a separate LiveKit server.

## Optional gateway

Set `ADMIN_KEY` in the root `.env` before enabling APISIX and etcd:

```powershell
docker compose --profile gateway up -d --build
```

This starts the gateway on port 9080 and its local admin endpoint on port 9180.
Register and validate routes separately; this file does not install gateway
routes or add authentication plugins. Containers share the project's default
network, so gateway upstreams can use service names. Accounts listens internally
on `accounts-service:8000`, progress HTTP on `progress-api:8000`, content on
`content-service:4002`, and social on `social-service:3004`. All host HTTP ports
are bound to loopback for local development. The project has its own network and
does not require the standalone `api-gateway_apisix` network.

## Logs, later starts, and stopping

```powershell
docker compose logs -f social-service
docker compose up -d --no-build --wait
docker compose --profile gateway down
```

The project name is `recallmind-main`, so it has its own volumes. `down` retains
data and keys; `down -v` erases them. Changing `LOCAL_DB_PASSWORD` after database
initialization also requires updating the database role's password.

## Push these files to GitHub

From this repository's `main` branch:

```powershell
git add compose.yaml .dockerignore .env.example .gitignore COMPOSE.md GRPC.md README.md deploy rpc scripts services/accounts-service/app/main.py services/accounts-service/app/grpc_service.py services/content-service/app/main.py services/content-service/app/grpc_service.py services/content-service/app/integration_routes.py services/progress-service/main.py services/progress-service/docker-compose.yml services/progress-service/progress_grpc_server.py services/progress-service/proto services/progress-service/streak_service.py services/progress-service/test_grpc_client.py services/social-service/src/grpc.js services/social-service/src/server.js services/social-service/package.json services/social-service/package-lock.json
git diff --cached --stat
git commit -m "Add gRPC support across all services and main Compose setup"
git push origin main
```

Commit the template `.env.example`, not your real `.env` or generated keys.
The root `.gitignore` already ignores `.env`.
