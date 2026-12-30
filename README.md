# RecallMind — Social Microservice

> A backend microservice that enables students to connect, collaborate, exchange real-time messages and participate in peer teach-back learning sessions.

![Node.js](https://img.shields.io/badge/Node.js-24-339933?logo=nodedotjs&logoColor=white)
![Express](https://img.shields.io/badge/Express.js-5-333333?logo=express&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white)
![Socket.IO](https://img.shields.io/badge/Socket.IO-Real--time-010101?logo=socketdotio&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Containerized-2496ED?logo=docker&logoColor=white)
![API](https://img.shields.io/badge/REST_API-25_endpoints-2563EB)
![Status](https://img.shields.io/badge/Backend-Merged-198754)
![Deployment](https://img.shields.io/badge/Deployment-Needs_verification-EAB308)

## 1. Project at a glance

| Item | Details |
| --- | --- |
| Project | RecallMind |
| Microservice | `social-service` |
| Location | `services/social-service/` |
| Version in reviewed commit | 1.2.1 |
| Architecture | Independent Node.js microservice |
| REST API | 25 method-and-path combinations |
| Internal port / host port | 3004 / 4004 |
| Proposed API gateway prefix | `/social` |
| Status | Backend merged; deployment and end-to-end integration require verification |

The social service owns social relationships, group membership, persistent chat, peer teach-back and authorization for audio/video calls. The accounts service supplies authenticated identities; LiveKit handles media transport. The social service does not replace either of them.

## 2. Development statistics

| Metric | Count |
| --- | ---: |
| REST API endpoints | **25** |
| GET endpoints | **13 (52%)** |
| POST endpoints | **12 (48%)** |
| Functional API groups | **5** |
| Social database tables | **5** |
| Socket.IO event types documented | **11** |
| Automated tests reported passed by PR author | **31** |
| Files added in social-service commit | **35** |
| Lines added in social-service commit | **4,193** |

> These are snapshot figures from [PR #11](https://github.com/kaaa44439-oss/Nanga_naaluperu/pull/11) and [commit b487e9e](https://github.com/kaaa44439-oss/Nanga_naaluperu/commit/b487e9e36f9e46eb7fc086b8ab21ca0b6f48030987a7f086426850a2777afeab), merged on 28 December 2026. Lines include dependencies' lockfile, documentation, configuration and tests; they are not exclusively handwritten application code. Test results were reported in the PR, not independently rerun here.

### HTTP method distribution

```mermaid
pie showData
    title REST API methods (25 endpoints)
    "GET" : 13
    "POST" : 12
```

### Endpoint distribution by module

| Module | GET | POST | Total | Share |
| --- | ---: | ---: | ---: | --- |
| Health & identity | 3 | 0 | 3 | 12% |
| Friends & connections | 4 | 2 | 6 | 24% |
| Study groups & history | 3 | 2 | 5 | 20% |
| Peer teach-back | 2 | 6 | 8 | 32% |
| Calls | 1 | 2 | 3 | 12% |
| **Total** | **13** | **12** | **25** | **100%** |

```text
Health & identity       ███       3
Friends & connections   ██████    6
Study groups & history  █████     5
Peer teach-back         ████████  8
Calls                   ███       3
```

One block represents one implemented REST method-and-path combination.

## 3. System architecture

```mermaid
flowchart TD
    F["RecallMind frontend"]
    G["Apache APISIX gateway<br/>Proposed /social route"]
    S["Social service<br/>Node.js + Express · port 3004"]
    A["Accounts service<br/>RS256 token issuer"]
    P[("PostgreSQL<br/>Social data")]
    L["LiveKit media server"]
    F -->|"REST / Socket.IO"| G
    G -->|"Strip /social and forward"| S
    A -.->|"JWT trust via public key"| S
    S -->|"Parameterized SQL"| P
    S -->|"Issue scoped access token"| F
    F -->|"Audio / video media"| L
    classDef primary fill:#dbeafe,stroke:#2563eb,color:#123157
    classDef infra fill:#e6f4ea,stroke:#238636,color:#183a25
    class S primary
    class P,L infra
```

**Gateway integration:** the reviewed route forwards HTTP traffic to `social-service:3004`. The gateway owner must register the supplied route and validate WebSocket routing and TLS. Native HTTPS is also supported by the service when configured.

## 4. Technology stack

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Runtime | Node.js 24 | Execute the backend |
| API framework | Express.js | HTTP routes and middleware |
| Database | PostgreSQL, pg | Persistence and connection pooling |
| Real-time | Socket.IO | Messaging and notifications |
| Media | LiveKit server SDK | Issue room-specific media tokens |
| Identity | JSON Web Token, RS256 | Verify accounts-service tokens |
| Transport security | TLS 1.2+ (optional native HTTPS) | Encrypted communication when configured |
| Infrastructure | Docker, Docker Compose | Build and deploy the service |
| API gateway | Apache APISIX | Routing and prefix rewriting |
| Tests | Node test runner, Supertest, PGlite, Socket.IO client | API, database and real-time validation |
| Formatting | Prettier | Source consistency |

## 5. Feature implementation status

| Feature | Backend implementation | Integration / deployment |
| --- | --- | --- |
| Health and readiness checks | ✅ Implemented | Verify running container and DB |
| JWT verification | ✅ Implemented | Verify actual accounts-service tokens and public key |
| Friend requests and connections | ✅ Implemented | Verify frontend workflow |
| Study groups and member checks | ✅ Implemented | Verify frontend workflow |
| Persistent real-time group chat | ✅ Implemented | Verify frontend and gateway WebSockets |
| Peer teach-back request lifecycle | ✅ Implemented | Verify frontend workflow |
| Audio/video room authorization | ✅ Implemented | LiveKit server and credentials required |
| PostgreSQL schema and migrations | ✅ Implemented | Apply migrations to deployment database |
| API rate limiting and input validation | ✅ Implemented | Validate operational limits |
| Native HTTPS / security headers | ✅ Configurable support | Configure trusted certificates and validate TLS |
| Container image and health checks | ✅ Defined; build reported successful | Verify deployed image |
| APISIX route configuration | ✅ Prepared | Gateway registration and end-to-end validation pending verification |

Status refers to code in the reviewed merged commit. It does not establish that features are already live.

## 6. REST API reference

Access the service directly at `http://localhost:4004` (standalone configuration). The proposed gateway path adds `/social` before every native route; for example, `POST /social/friends/request` maps to `POST /friends/request`.

| Method | Native endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Process liveness (public) |
| GET | `/ready` | Database readiness (public) |
| GET | `/me` | Current authenticated ID |
| GET | `/connections` | Friends and shared-group connections |
| POST | `/friends/request` | Create friendship request |
| POST | `/friends/accept` | Accept incoming request |
| GET | `/friends` | List accepted friends |
| GET | `/friends/requests` | Incoming pending friend requests |
| GET | `/friends/requests/sent` | Outgoing pending friend requests |
| POST | `/groups` | Create group |
| GET | `/groups` | List user's groups |
| POST | `/groups/:id/join` | Join existing group |
| GET | `/groups/:id` | Get member IDs |
| GET | `/groups/:id/messages` | Retrieve paginated saved messages |
| POST | `/teach-back/requests` | Create a peer learning request |
| GET | `/teach-back/requests` | List participant's requests |
| GET | `/teach-back/requests/:id` | Get a specific request |
| POST | `/teach-back/requests/:id/accept` | Accept request |
| POST | `/teach-back/requests/:id/decline` | Decline request |
| POST | `/teach-back/requests/:id/cancel` | Cancel request |
| POST | `/teach-back/requests/:id/complete` | Complete accepted session |
| POST | `/teach-back/requests/:id/token` | Get authorized teach-back call token |
| GET | `/call/config` | Get media provider configuration |
| POST | `/call/token` | Get authorized call token |
| POST | `/call/invite` | Notify authorized participants |

Protected endpoints require `Authorization: Bearer <accounts_access_token>`. The `:id` segment is an integer path parameter, not a literal URL component.

### Request lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant G as APISIX
    participant S as Social service
    participant D as PostgreSQL
    C->>G: POST /social/friends/request + JWT
    G->>S: POST /friends/request
    S->>S: Rate limit, verify JWT, validate input
    S->>D: Insert pending friendship
    D-->>S: Saved relationship
    S-->>C: Socket.IO notification (if connected)
    S-->>G: HTTP response
    G-->>C: HTTP response
```

## 7. Real-time communication

Socket.IO uses `/socket.io` and authenticates connections using the accounts JWT. It is counted separately from REST endpoints.

| Client to server | Server to client or participants |
| --- | --- |
| `authenticate` | `authenticated`, `auth-error` |
| `join-group` | `chat-error` (on failure) |
| `send-message` | `new-message`, `chat-error` |
| — | `friends-updated` |
| — | `teach-back-request`, `teach-back-updated` |
| — | `call-incoming` |

Messages are saved to PostgreSQL before broadcasting. The server checks authentication and group membership before handling group chat events.

### Teach-back workflow

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Accepted: Recipient accepts
    Pending --> Declined: Recipient declines
    Pending --> Expired: Pending for 24 hours
    Pending --> Cancelled: Requester cancels
    Accepted --> Completed: A participant completes
    Accepted --> Cancelled: Requester cancels
    Declined --> [*]
    Expired --> [*]
    Completed --> [*]
    Cancelled --> [*]
```

The backend issues LiveKit tokens only to permitted users. Completing or cancelling a session stops new token issuance; ending an existing media connection requires separate client or media-server action.

## 8. Database overview

```mermaid
erDiagram
    GROUPS ||--o{ GROUP_MEMBERS : includes
    GROUP_MEMBERS ||--o{ MESSAGES : authors
    GROUPS o|--o{ TEACH_BACK_REQUESTS : context
    FRIENDSHIPS {
        integer id PK
        integer requester_id
        integer addressee_id
        text status
    }
    GROUPS {
        integer id PK
        text name
        integer created_by
    }
    GROUP_MEMBERS {
        integer group_id PK, FK
        integer user_id PK
    }
    MESSAGES {
        integer id PK
        integer group_id FK
        integer user_id FK
        text body
        timestamptz sent_at
    }
    TEACH_BACK_REQUESTS {
        integer id PK
        integer requester_id
        integer recipient_id
        integer group_id FK
        text topic
        text kind
        text status
        timestamptz expires_at
    }
```

Account IDs are references to external identities. The social tables deliberately do not rely on foreign keys into accounts-service tables. Migration files: `sql/001-social.sql` and `sql/002-teach-back.sql`.

## 9. Security controls

| Control | Implementation |
| --- | --- |
| Authentication | Verify RS256 JWT using accounts public key; require token expiry |
| Authorization | Friendship, group membership and participant checks |
| SQL injection mitigation | Parameterized queries |
| HTTP and Socket.IO rate limits | 120 requests/minute for protected HTTP API and 120 events/minute per socket connection |
| Transport security | Optional native HTTPS with TLS 1.2 minimum |
| Browser security | Origin allowlist, security headers and HSTS on secure requests |
| Validation | 32 KB HTTP JSON body limit, ID validation and field length limits |
| Secrets | Runtime environment and read-only key/certificate mounts |
| Containers | Multi-stage build and non-root runtime user |

The reviewed gateway route currently uses HTTP internally. HTTPS on the gateway-to-backend hop is a separately configurable deployment decision. JWTs authenticate requests but do not encrypt data. No production security audit or penetration-test result is claimed.

## 10. Run locally

To start all backend services together, use the root [compose.yaml](compose.yaml).
See [COMPOSE.md](COMPOSE.md) for setup, optional gateway, and GitHub push commands.
All four services expose gRPC alongside HTTP in this stack; see [GRPC.md](GRPC.md)
for supported methods, ports, authentication, and integration checks.

### Prerequisites

- Docker and Docker Compose (or Node.js 24 with npm for source-based development).
- Accessible PostgreSQL database.
- Account-service RS256 public key.
- LiveKit server URL and credentials for actual calls (optional for other social features).
- Correct allowed origins for the frontend/gateway.

```bash
git clone https://github.com/kaaa44439-oss/Nanga_naaluperu.git
cd Nanga_naaluperu/services/social-service
cp .env.example .env
```

Configure the database URL and authentication settings in `.env` before continuing. Use the public key path expected by Compose; keep private keys and real secrets outside the repository.

```bash
docker compose build
docker compose run --rm social-service node scripts/migrate.js
docker compose up -d
```

Check the standalone service:

```bash
curl http://localhost:4004/health
curl http://localhost:4004/ready
```

For source-based checks (Node.js 24), from the service directory:

```bash
npm ci
npm run check
npm run format:check
npm test
```

Default tests use isolated PGlite storage. Do not point destructive database tests at a shared or production database. See the service's validation documentation for explicit test-database safeguards.

## 11. Repository structure

```text
services/social-service/
├── src/
│   ├── server.js             # Startup and graceful shutdown
│   ├── app.js                # HTTP routes and middleware
│   ├── auth.js               # JWT verification
│   ├── middleware.js         # Bearer-token authentication
│   ├── repository.js         # Social database operations
│   ├── chat.js               # Socket.IO events
│   ├── teach-back.js         # Peer learning lifecycle
│   ├── calls.js              # LiveKit room authorization
│   ├── config.js             # Runtime configuration
│   ├── db.js                 # PostgreSQL pool
│   ├── errors.js             # Error responses
│   └── validation.js         # Input checks
├── sql/                      # Database schema migrations
├── scripts/                  # Migration and health check scripts
├── test/social.test.js        # Automated test suite
├── docs/API.md                # Detailed API reference
├── integration/apisix/        # Optional gateway integration
├── Dockerfile
├── compose.yaml
├── package.json
├── .env.example
├── BACKEND.md
├── VALIDATION.md
└── README.md
```

## 12. Remaining work and roadmap

The following items are deployment verification tasks or recommended improvements, **not a claim that all are currently unfinished in the wider project**.

### P0 — Integration before release

- [ ] Apply migrations and validate connectivity against the intended PostgreSQL environment.
- [ ] Verify accounts-service token interoperability and public-key mounting.
- [ ] Register the APISIX `/social` route and check prefix stripping, HTTP routing and WebSocket upgrade.
- [ ] Configure LiveKit and test room authorization with real media sessions.
- [ ] Integrate and test frontend friendship, group chat, teach-back and call flows.
- [ ] Configure production TLS at the gateway or service, verify hostname and certificate chain, and decide internal-hop encryption.
- [ ] Run all automated tests and smoke tests against the release environment.

### P1 — Reliability and hardening

- [ ] Add centralized logs, metrics and alerting for latency, error rate, database health and socket connections.
- [ ] Add CI validation for syntax, formatting, tests and Docker builds if not already enforced.
- [ ] Add coordinated rate limiting and a shared Socket.IO adapter before scaling horizontally.
- [ ] Perform dependency, container, access-control and configuration security checks.
- [ ] Define database backup, restoration and migration rollback procedures.

### P2 — Future improvements

- [ ] Introduce private study groups, group invitations and moderation.
- [ ] Add friendship rejection/removal and group leave or administration workflows if required by product scope.
- [ ] Add message read receipts, moderation and reporting if required.
- [ ] Handle active LiveKit session termination when a teach-back request closes, if required.
- [ ] Improve user display details through accounts-service integration and define retention policies.

```mermaid
flowchart LR
    A["Backend implementation<br/>Merged"] --> B["P0: Integration<br/>Verify deployment"]
    B --> C["P1: Reliability<br/>Harden and monitor"]
    C --> D["P2: Improvements<br/>Expand product scope"]
    classDef done fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef next fill:#fef3c7,stroke:#d97706,color:#78350f
    class A done
    class B next
```

No arbitrary project-completion percentage is shown: completion requires an agreed scope and verified status for each milestone.

## 13. References and contribution

- [Project repository](https://github.com/kaaa44439-oss/Nanga_naaluperu)
- [Social-service source and documentation](https://github.com/kaaa44439-oss/Nanga_naaluperu/tree/main/services/social-service)
- [Merged social-service pull request #11](https://github.com/kaaa44439-oss/Nanga_naaluperu/pull/11)
- [Reviewed implementation commit b487e9e](https://github.com/kaaa44439-oss/Nanga_naaluperu/commit/b487e9e36f9e46eb7fc086b8ab21ca0b6f48030987a7f086426850a2777afeab)

Social-service contribution in the reviewed commit: [asuwathkumaresh07-cyber](https://github.com/asuwathkumaresh07-cyber).

**Scope:** This README documents the social microservice based on the reviewed merged implementation and its endpoint inventory; it does not claim statistics or completion status for the entire RecallMind repository.
