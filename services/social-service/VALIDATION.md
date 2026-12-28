# Testing

```powershell
npm.cmd ci
npm.cmd run check
npm.cmd run format:check
npm.cmd test
```

The suite uses PGlite for isolated PostgreSQL storage, Supertest for HTTP requests,
and Socket.IO clients for realtime behavior. It does not use the development database.

Coverage includes authentication, friendship ownership, group membership, persisted
chat, pagination, call permissions, and the teach-back request lifecycle. RSA tests
generate temporary keys and use the same RS256/sub token format as accounts-service.

## Test against PostgreSQL

Create a separate disposable database and set:

```powershell
$env:TEST_DATABASE_URL = 'postgresql://USER:PASSWORD@localhost:5432/social_test'
$env:CONFIRM_TEST_DATABASE_RESET = 'yes'
npm.cmd test
Remove-Item Env:TEST_DATABASE_URL
Remove-Item Env:CONFIRM_TEST_DATABASE_RESET
```

These tests truncate the social tables in the selected test database. The reset
flag is required; `DATABASE_URL` is never used as a fallback.

## Deployment checks

The image has been built from this service folder and checked with the existing
accounts public key. Live deployment still needs the team's database URL, media
server configuration, and HTTPS certificates. Application tests do not replace
deployment checks against those real services.
