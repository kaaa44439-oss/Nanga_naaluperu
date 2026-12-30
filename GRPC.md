# gRPC across the services

The main `compose.yaml` enables gRPC in every application alongside its existing
HTTP API. `GRPC_ENABLED=true` starts each server; leaving it disabled preserves
the standalone HTTP workflow. The shared Python runtime and generated bindings
live in `rpc/`. Compose's root-context Dockerfiles package them with each service.
The standalone progress Compose file also uses this shared build; its gRPC server
requires an accounts server at `ACCOUNTS_GRPC_TARGET` (by default the host's port
50052) in addition to its existing database settings.

| Service | Docker target | Default host address | Application methods |
| --- | --- | --- | --- |
| Accounts | `accounts-service:50052` | `localhost:50052` | `GetCurrentUser` |
| Content | `content-service:50053` | `localhost:50053` | `CompleteQuiz`, `GetStudyOverview` |
| Progress | `progress-api:50051` | `localhost:50051` | `CompleteDailyQuiz`, `GetStudyStats` |
| Social | `social-service:50054` | `localhost:50054` | `GetConnections` |

Contracts are in `rpc/recallmind.proto` and
`services/progress-service/proto/progress.proto`. These are the supported gRPC
methods; other existing REST endpoints remain HTTP endpoints. gRPC is for
application communication, while chat remains Socket.IO and media remains LiveKit.

## Run and verify

Follow [COMPOSE.md](COMPOSE.md) to configure the root `.env`. Configure unused
HTTP and gRPC host ports if another stack is already running, then:

```powershell
docker compose up -d --build --wait
docker compose ps -a
Get-Content -Raw scripts/smoke_grpc.py | docker compose exec -T content-service python -
```

The integration script creates two uniquely named development users and exercises
all four gRPC servers, HTTP compatibility, authentication, quiz completion,
duplicate handling, friendships, groups, and user isolation. Run it against a
local development stack. It uses internal Docker addresses when run inside the
content container, so customized host ports do not affect the checks.

Every server implements `grpc.health.v1.Health/Check`. The health request can
name `recallmind.AccountsService`, `recallmind.ContentService`,
`recallmind.ProgressService`, or `recallmind.SocialService` on its respective
server. An empty service name checks the overall server.

## Authentication and connected calls

Register and log in through accounts' existing `/auth/registration` and
`/auth/login` HTTP endpoints. Supply its `access_token` with every application
RPC using metadata:

```text
authorization: Bearer <access_token>
```

Health checks do not require a token. Accounts verifies the signature, expiry,
and account existence. Other services forward the caller's token to accounts;
they do not accept a caller-supplied identity without checking it. Progress
accepts an empty `user_id` or the authenticated caller's ID; another ID returns
`PERMISSION_DENIED`. This authentication requirement also applies to the existing
`CompleteDailyQuiz` RPC. The manual progress client reads `ACCESS_TOKEN`.

Content's `CompleteQuiz` resolves the authenticated user with accounts and calls
progress over gRPC. `GetStudyOverview` gets the current account, progress stats,
and social connections over gRPC and returns a single response. Social's
`GetConnections` checks the account over gRPC before reading its own database.
Content also exposes HTTP `POST /quizzes/complete` and `GET /study/overview` as
entry points to these connected operations when gRPC is enabled.

Downstream calls have a five-second default timeout and respect incoming gRPC
deadlines. `GRPC_TIMEOUT_SECONDS` configures that timeout; `GRPC_BIND_ADDRESS`
can override a server's listen address. Client targets are configured through
`ACCOUNTS_GRPC_TARGET`, `PROGRESS_GRPC_TARGET`, and `SOCIAL_GRPC_TARGET` in Compose.

This is a local development setup: gRPC uses plaintext on the private Docker
network, and published host ports bind to loopback. A remote deployment needs
authenticated encrypted transport before exposing these listeners remotely.

## Regenerate Python bindings

The generated Python files are committed, so running the stack does not require
protoc on your computer. After changing the Protobuf contracts, install the
development tools in a virtual environment and regenerate from the repository root:

```powershell
python -m venv .runtime/grpc-tools
.runtime/grpc-tools/Scripts/python.exe -m pip install -r rpc/requirements-dev.txt
.runtime/grpc-tools/Scripts/python.exe scripts/generate_proto.py
```

The generator writes shared bindings to `rpc/` and refreshes the existing
`services/progress-service/proto` client bindings from the same contract.
Social loads the Protobuf contracts at runtime using `@grpc/proto-loader`.
