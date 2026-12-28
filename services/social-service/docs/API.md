# API reference

Protected routes require `Authorization: Bearer <accounts access_token>`.
`GET /me` returns the signed-in numeric account ID. Identity always comes from the
verified token, including socket events.

## HTTP routes

| Method | Path                                | Purpose                                          |
| ------ | ----------------------------------- | ------------------------------------------------ |
| GET    | `/health`                           | Process liveness; public                         |
| GET    | `/ready`                            | Database readiness; public                       |
| GET    | `/me`                               | Signed-in account ID                             |
| GET    | `/connections`                      | Friends and shared-group connections             |
| POST   | `/friends/request`                  | Request friendship with `addresseeId`            |
| POST   | `/friends/accept`                   | Accept an incoming `friendshipId`                |
| GET    | `/friends`                          | Accepted friendships                             |
| GET    | `/friends/requests`                 | Incoming pending requests                        |
| GET    | `/friends/requests/sent`            | Outgoing pending requests                        |
| POST   | `/groups`                           | Create a group with `name`                       |
| GET    | `/groups`                           | List the user's groups                           |
| POST   | `/groups/:id/join`                  | Join a group                                     |
| GET    | `/groups/:id`                       | Member IDs; members only                         |
| GET    | `/groups/:id/messages`              | Saved messages; members only                     |
| POST   | `/teach-back/requests`              | Ask another student to discuss a topic           |
| GET    | `/teach-back/requests`              | List the user's teach-back requests              |
| GET    | `/teach-back/requests/:id`          | Read a request; participants only                |
| POST   | `/teach-back/requests/:id/accept`   | Recipient accepts                                |
| POST   | `/teach-back/requests/:id/decline`  | Recipient declines                               |
| POST   | `/teach-back/requests/:id/cancel`   | Requester cancels                                |
| POST   | `/teach-back/requests/:id/complete` | Either participant completes an accepted request |
| POST   | `/teach-back/requests/:id/token`    | Join an accepted teach-back call                 |
| GET    | `/call/config`                      | Media server URL and availability                |
| POST   | `/call/token`                       | Obtain an authorized room token                  |
| POST   | `/call/invite`                      | Invite the room's other participants             |

Existing friends/group/call routes return HTTP 200 on success. Creating a teach-back
request returns 201. Errors use `{ "error": "message" }` with an appropriate status.

Group names allow 1-120 characters; messages allow 1-4000. IDs are positive 32-bit
integers. Duplicate friendships and memberships are constrained in PostgreSQL.
Groups use open joining: authenticated users can join by ID.

## Teach-back requests

```json
{
  "recipientId": 17,
  "topic": "Krebs cycle",
  "kind": "video",
  "groupId": 5
}
```

`topic` is required and limited to 200 characters. `kind` defaults to `audio`.
With `groupId`, both users must belong to that group. Without it, they must be
accepted friends. The response includes the request ID, participants, topic, status,
timestamps, and `roomName`.

Pending requests expire after 24 hours. The recipient can accept or decline; the
requester can cancel a pending or accepted request. Either participant can complete
an accepted request. Only those two users can read it or obtain a call token.
Closing a request prevents new tokens; already joined media sessions still need a
client disconnect or media-server action.

List filters: `direction=incoming|outgoing|all`, optional `status`, `limit` (maximum
100), and `before`. Results are `{ requests, nextBefore }`.

## Calls

`POST /call/token` accepts `{ "roomName": "group-5-call" }` and returns
`{ "token": "...", "roomName": "group-5-call" }`.

- `group-5-call`: group members.
- `direct-17-42-call`: accepted friends, with IDs in ascending order.
- `teach-back-10-call`: the two participants in accepted request 10.

Tokens expire within ten minutes and grant publishing/subscribing for that room.
`POST /call/invite` accepts `roomName` and `kind` (`audio` or `video`). The API issues
tokens and invitations; the client connects to LiveKit for the media session.

## Socket.IO

Connect with the normal `/socket.io` path. Authenticate within ten seconds:

| Direction              | Event                | Payload                                             |
| ---------------------- | -------------------- | --------------------------------------------------- |
| Client -> server       | `authenticate`       | `{ token }`                                         |
| Server -> client       | `authenticated`      | `{ userId }`                                        |
| Server -> client       | `auth-error`         | `{ error }`                                         |
| Client -> server       | `join-group`         | `{ groupId }`                                       |
| Client -> server       | `send-message`       | `{ groupId, body }`                                 |
| Server -> group        | `new-message`        | `{ groupId, userId, body, sentAt }`                 |
| Server -> client       | `chat-error`         | `{ error, status }`                                 |
| Server -> participants | `friends-updated`    | `{}`                                                |
| Server -> recipient    | `teach-back-request` | `{ request }`                                       |
| Server -> participants | `teach-back-updated` | `{ request }`                                       |
| Server -> invitees     | `call-incoming`      | Room, kind, sender, and optional teach-back context |

Wait for the `join-group` acknowledgement before sending. Messages are saved before
broadcast. Expired sessions disconnect; reconnect with a fresh accounts token.

Message history accepts `limit` (default 50, maximum 100) and `before`. It returns
`{ messages, nextBefore }`, with each page in chronological order.
