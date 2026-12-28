# RecallMind social service

Friends, study groups, group chat, and peer teach-back sessions for RecallMind.
The service is a Node.js API with PostgreSQL storage and Socket.IO for live updates.
LiveKit handles audio and video transport.

## Run locally

Requires Docker, a PostgreSQL database, and the accounts-service public key at
`../accounts-service/keys/public_key.pem`.

```powershell
Copy-Item .env.example .env
```

Set `DATABASE_URL` in `.env`, then run:

```powershell
docker compose build
docker compose run --rm social-service node scripts/migrate.js
docker compose up -d
```

The API is available at `http://localhost:4004`. Check `/health` for liveness and
`/ready` for database access. `docker compose logs -f social-service` shows service logs.

Use a plain `postgresql://` or `postgres://` connection URL. Preserve your database
provider's TLS settings. Migrations create the social tables; they do not access
the accounts, content, or progress tables.

## Authentication

Send the accounts-service `access_token` in the `Authorization: Bearer <token>` header.
This project's accounts service signs RS256 tokens and stores the account ID in `sub`.
HTTP requests and Socket.IO connections use the same verification code.

Compose mounts the public key read-only. Restart the service after a coordinated
key rotation. User IDs belong to accounts and stay the same across devices.

## Configuration

| Setting                     | Purpose                                       |
| --------------------------- | --------------------------------------------- |
| `DATABASE_URL`              | PostgreSQL connection string                  |
| `JWT_ALGORITHM`             | `RS256` for this project                      |
| `JWT_PUBLIC_KEY_FILE`       | Public-key path inside the container          |
| `ALLOWED_ORIGINS`           | Comma-separated browser origins               |
| `VIDEO_SDK_APP_ID`          | LiveKit API key                               |
| `VIDEO_SDK_APP_CERTIFICATE` | LiveKit API secret                            |
| `LIVEKIT_URL`               | Public `wss://` endpoint for the media server |

Calls need a separate LiveKit server. Friends, groups, and chat can run without
media credentials. TLS settings and image deployment are covered in [BACKEND.md](BACKEND.md).

## Development

Requires Node.js 24.

```powershell
npm.cmd ci
npm.cmd run check
npm.cmd run format:check
npm.cmd test
```

`npm.cmd run dev` starts the server with file watching. When running outside Docker,
set `JWT_PUBLIC_KEY_FILE` to the public key's host path. `npm.cmd run format` applies
the project formatter.

## Reference

- [API and socket events](docs/API.md)
- [Tests](VALIDATION.md)
- [Docker and HTTPS deployment](BACKEND.md)

The optional files in `integration/apisix/` can be handed to the gateway owner.
The normal Compose command starts only this service and publishes port 4004 on loopback.
