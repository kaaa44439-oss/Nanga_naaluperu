const { test, before, beforeEach, afterEach, after } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { once } = require('node:events');
const request = require('supertest');
const jwt = require('jsonwebtoken');
const { io: connectSocket } = require('socket.io-client');
const { PGlite } = require('@electric-sql/pglite');
const { Pool } = require('pg');
const { createApplication } = require('../src/app');
const { loadConfig } = require('../src/config');
const { migrate } = require('../scripts/migrate');
const fs = require('node:fs');
const os = require('node:os');
const { generateKeyPairSync } = require('node:crypto');

const secret = 'test-only-social-jwt-secret-at-least-32-characters';
const videoSecret = 'test-only-livekit-secret-at-least-32-characters';
process.env.JWT_SECRET = secret;
let database;
let pool;
let service;
let baseUrl;
let http;
let sockets = [];
const token = (userId, options = {}) =>
  jwt.sign({ userId }, secret, { expiresIn: '1h', ...options });
const auth = (userId) => ({ Authorization: `Bearer ${token(userId)}` });

before(async () => {
  if (process.env.TEST_DATABASE_URL) {
    if (process.env.CONFIRM_TEST_DATABASE_RESET !== 'yes') {
      throw new Error(
        'Tests erase social tables. Set CONFIRM_TEST_DATABASE_RESET=yes only for a disposable TEST_DATABASE_URL.',
      );
    }
    pool = new Pool({ connectionString: process.env.TEST_DATABASE_URL });
  } else {
    // Keep test data separate from development databases.
    database = await PGlite.create();
    pool = {
      async query(sql, values) {
        const result = values
          ? await database.query(sql, values)
          : (await database.exec(sql)).at(-1);
        return {
          rows: result.rows || [],
          rowCount: result.affectedRows || result.rows?.length || 0,
        };
      },
      async connect() {
        return { query: this.query.bind(this), release() {} };
      },
      async end() {
        await database.close();
      },
    };
  }
  await migrate(pool);
  const config = loadConfig({
    DATABASE_URL: 'postgresql://unused/isolated-test-database',
    JWT_SECRET: secret,
    ALLOWED_ORIGINS: 'http://localhost:3004',
    VIDEO_SDK_APP_ID: 'test-key',
    VIDEO_SDK_APP_CERTIFICATE: videoSecret,
    LIVEKIT_URL: 'wss://media.example.test',
  });
  service = createApplication({ pool, config });
  await new Promise((resolve) => service.server.listen(0, '127.0.0.1', resolve));
  baseUrl = `http://127.0.0.1:${service.server.address().port}`;
  http = request(service.server);
});

beforeEach(async () => {
  service.apiLimiter.resetKey('127.0.0.1');
  await pool.query(
    'TRUNCATE teach_back_requests, messages, group_members, groups, friendships RESTART IDENTITY CASCADE',
  );
});
afterEach(() => {
  for (const socket of sockets) socket.disconnect();
  sockets = [];
});
after(async () => {
  if (service) await new Promise((resolve) => service.io.close(resolve));
  if (pool) await pool.end();
});

async function newSocket(userId) {
  const socket = connectSocket(baseUrl, {
    transports: ['websocket'],
    forceNew: true,
    reconnection: false,
  });
  sockets.push(socket);
  await once(socket, 'connect', { signal: AbortSignal.timeout(5000) });
  if (userId !== undefined) {
    const authenticated = once(socket, 'authenticated', { signal: AbortSignal.timeout(5000) });
    socket.emit('authenticate', { token: token(userId) });
    assert.deepEqual((await authenticated)[0], { userId });
  }
  return socket;
}

function emit(socket, event, data) {
  return new Promise((resolve, reject) =>
    socket
      .timeout(5000)
      .emit(event, data, (error, result) => (error ? reject(error) : resolve(result))),
  );
}

async function createGroup(userId = 1, name = 'Biology study group') {
  const response = await http.post('/groups').set(auth(userId)).send({ name }).expect(200);
  assert.deepEqual(Object.keys(response.body), ['id']);
  return response.body.id;
}

test('health and readiness work; backend exposes no frontend or browser bundle', async () => {
  assert.deepEqual((await http.get('/health').expect(200)).body, {
    status: 'ok',
    service: 'social-service',
  });
  await http.get('/ready').expect(200);
  await http.get('/demo/').set(auth(1)).expect(404);
  await http.get('/socket.io/socket.io.js').set(auth(1)).expect(400);
});

test('core API stays available without media credentials', async () => {
  const standalone = createApplication({
    pool,
    config: loadConfig({
      DATABASE_URL: 'postgresql://unused/isolated-test-database',
      JWT_SECRET: secret,
    }),
  });
  await new Promise((resolve) => standalone.server.listen(0, '127.0.0.1', resolve));
  try {
    const api = request(standalone.server);
    await api.get('/health').expect(200);
    await api.get('/friends').set(auth(1)).expect(200);
    await api.get('/demo/').set(auth(1)).expect(404);
  } finally {
    await new Promise((resolve) => standalone.io.close(resolve));
  }
});

test('protected endpoints reject missing, forged, expired, malformed, and invalid-identity tokens', async () => {
  assert.deepEqual((await http.get('/friends').expect(401)).body, { error: 'No token provided' });
  for (const value of [
    'not-a-jwt',
    jwt.sign({ userId: 1 }, 'wrong-secret'),
    token(1, { expiresIn: -1 }),
    token('1'),
    token(0),
  ]) {
    await http.get('/friends').set('Authorization', `Bearer ${value}`).expect(401);
  }
  await http
    .get('/friends')
    .set('Authorization', `Basic ${token(1)}`)
    .expect(401);
  await http
    .get('/friends')
    .set('Authorization', `Bearer ${token(1)} extra`)
    .expect(401);
});

test('friend requests and acceptance update both participants', async () => {
  assert.deepEqual(
    (
      await http
        .post('/friends/request')
        .set(auth(1))
        .send({ addresseeId: 2, userId: 99 })
        .expect(200)
    ).body,
    { ok: true },
  );
  const incoming = (await http.get('/friends/requests').set(auth(2)).expect(200)).body;
  assert.deepEqual(incoming, [{ id: 1, requester_id: 1, addressee_id: 2, status: 'pending' }]);
  assert.deepEqual((await http.get('/friends').set(auth(1))).body, []);
  await http.post('/friends/accept').set(auth(1)).send({ friendshipId: 1 }).expect(404);
  await http.post('/friends/accept').set(auth(3)).send({ friendshipId: 1 }).expect(404);
  assert.deepEqual(
    (await http.post('/friends/accept').set(auth(2)).send({ friendshipId: 1 }).expect(200)).body,
    { ok: true },
  );
  const expected = [{ ...incoming[0], status: 'accepted' }];
  assert.deepEqual((await http.get('/friends').set(auth(1))).body, expected);
  assert.deepEqual((await http.get('/friends').set(auth(2))).body, expected);
  await http.post('/friends/accept').set(auth(2)).send({ friendshipId: 1 }).expect(404);
});

test('friendships reject self-requests, duplicate pairs, reverse pairs, and invalid IDs', async () => {
  await http.post('/friends/request').set(auth(1)).send({ addresseeId: 1 }).expect(400);
  for (const addresseeId of [0, -1, '2', 1.5, null, 2147483648]) {
    await http.post('/friends/request').set(auth(1)).send({ addresseeId }).expect(400);
  }
  await http.post('/friends/request').set(auth(1)).send({ addresseeId: 2 }).expect(200);
  await http.post('/friends/request').set(auth(1)).send({ addresseeId: 2 }).expect(409);
  await http.post('/friends/request').set(auth(2)).send({ addresseeId: 1 }).expect(409);
});

test('sent requests stay visible as pending and friendship updates reach only the two participants', async () => {
  const first = await newSocket(1);
  const second = await newSocket(2);
  const outsider = await newSocket(3);
  const unrelated = [];
  outsider.on('friends-updated', (event) => unrelated.push(event));
  let firstUpdate = once(first, 'friends-updated', { signal: AbortSignal.timeout(5000) });
  let secondUpdate = once(second, 'friends-updated', { signal: AbortSignal.timeout(5000) });
  await http.post('/friends/request').set(auth(1)).send({ addresseeId: 2 }).expect(200);
  await Promise.all([firstUpdate, secondUpdate]);
  assert.deepEqual((await http.get('/friends/requests/sent').set(auth(1)).expect(200)).body, [
    { id: 1, requester_id: 1, addressee_id: 2, status: 'pending' },
  ]);
  assert.deepEqual((await http.get('/friends/requests/sent').set(auth(3)).expect(200)).body, []);
  firstUpdate = once(first, 'friends-updated', { signal: AbortSignal.timeout(5000) });
  secondUpdate = once(second, 'friends-updated', { signal: AbortSignal.timeout(5000) });
  await http.post('/friends/accept').set(auth(2)).send({ friendshipId: 1 }).expect(200);
  await Promise.all([firstUpdate, secondUpdate]);
  assert.deepEqual((await http.get('/friends/requests/sent').set(auth(1)).expect(200)).body, []);
  await emit(outsider, 'join-group', { groupId: 999 });
  assert.equal(unrelated.length, 0);
});

test('creating a group includes its creator, joining is idempotent, and lists are user-scoped', async () => {
  const groupId = await createGroup();
  assert.deepEqual((await http.get(`/groups/${groupId}`).set(auth(1))).body, { members: [1] });
  await http.post(`/groups/${groupId}/join`).set(auth(2)).expect(200);
  await http.post(`/groups/${groupId}/join`).set(auth(2)).expect(200);
  assert.deepEqual((await http.get(`/groups/${groupId}`).set(auth(2))).body, { members: [1, 2] });
  assert.deepEqual((await http.get('/groups').set(auth(1))).body, [
    { id: groupId, name: 'Biology study group', created_by: 1 },
  ]);
  assert.deepEqual((await http.get('/groups').set(auth(3))).body, []);
});

test('outsiders cannot read group members/history and missing groups return 404', async () => {
  const groupId = await createGroup();
  await http.get(`/groups/${groupId}`).set(auth(2)).expect(403);
  await http.get(`/groups/${groupId}/messages`).set(auth(2)).expect(403);
  await http.get('/groups/999').set(auth(1)).expect(404);
  await http.post('/groups/999/join').set(auth(1)).expect(404);
  await http.get('/groups/invalid').set(auth(1)).expect(400);
});

test('group names and request bodies are validated, with parameterized SQL preserving text', async () => {
  for (const name of ['', '   ', 'x'.repeat(121), null]) {
    await http.post('/groups').set(auth(1)).send({ name }).expect(400);
  }
  await http
    .post('/groups')
    .set(auth(1))
    .set('Content-Type', 'application/json')
    .send('{ broken')
    .expect(400);
  const name = "Robert'); DROP TABLE groups; --";
  await createGroup(1, name);
  assert.equal((await http.get('/groups').set(auth(1))).body[0].name, name);
});

test('HTTP and WebSocket connections enforce the configured origins', async () => {
  await http.get('/health').set('Origin', 'https://untrusted.example').expect(403);
  await http
    .get('/health')
    .set('Origin', 'http://localhost:3004')
    .expect('Access-Control-Allow-Origin', 'http://localhost:3004')
    .expect(200);
  const socket = connectSocket(baseUrl, {
    transports: ['websocket'],
    forceNew: true,
    reconnection: false,
    extraHeaders: { Origin: 'https://untrusted.example' },
  });
  sockets.push(socket);
  await once(socket, 'connect_error', { signal: AbortSignal.timeout(5000) });
  assert.equal(socket.connected, false);
});

test('chat requires authentication and membership, including before joining rooms', async () => {
  const groupId = await createGroup();
  const anonymous = await newSocket();
  assert.equal((await emit(anonymous, 'join-group', { groupId })).status, 401);
  const outsider = await newSocket(2);
  assert.equal((await emit(outsider, 'join-group', { groupId })).status, 403);
  assert.equal((await emit(outsider, 'send-message', { groupId, body: 'intrusion' })).status, 403);
  const owner = await newSocket(1);
  assert.equal((await emit(owner, 'send-message', { groupId, body: 'not joined' })).status, 403);
  assert.equal((await pool.query('SELECT * FROM messages')).rowCount, 0);
});

test('two members receive the same saved message with the server-verified sender identity', async () => {
  const groupId = await createGroup();
  await http.post(`/groups/${groupId}/join`).set(auth(2)).expect(200);
  const first = await newSocket(1);
  const second = await newSocket(2);
  await emit(first, 'join-group', { groupId });
  await emit(second, 'join-group', { groupId });
  const firstDelivery = once(first, 'new-message', { signal: AbortSignal.timeout(5000) });
  const secondDelivery = once(second, 'new-message', { signal: AbortSignal.timeout(5000) });
  assert.deepEqual(
    await emit(first, 'send-message', {
      groupId,
      userId: 999,
      body: 'Can someone explain the Krebs cycle?',
    }),
    { ok: true },
  );
  const [message] = await firstDelivery;
  assert.deepEqual((await secondDelivery)[0], message);
  assert.deepEqual(Object.keys(message).sort(), ['body', 'groupId', 'sentAt', 'userId']);
  assert.equal(message.userId, 1);
  assert.equal(message.groupId, groupId);
  assert.ok(Number.isFinite(Date.parse(message.sentAt)));
  const persisted = await pool.query('SELECT user_id, body FROM messages');
  assert.deepEqual(persisted.rows, [{ user_id: 1, body: message.body }]);
});

test('messages stay in their group and invalid chat input is rejected', async () => {
  const firstGroup = await createGroup(1, 'First');
  const secondGroup = await createGroup(2, 'Second');
  const first = await newSocket(1);
  const second = await newSocket(2);
  await emit(first, 'join-group', { groupId: firstGroup });
  await emit(second, 'join-group', { groupId: secondGroup });
  const received = [];
  second.on('new-message', (message) => received.push(message));
  for (const body of ['', ' ', 'x'.repeat(4001), null]) {
    assert.equal((await emit(first, 'send-message', { groupId: firstGroup, body })).status, 400);
  }
  await emit(first, 'send-message', { groupId: firstGroup, body: 'Only the first group' });
  // Acknowledgement on the second socket drains its event loop without a fixed sleep.
  await emit(second, 'join-group', { groupId: secondGroup });
  assert.equal(received.length, 0);
});

test('history uses a stable cursor, returns chronological pages, and validates pagination', async () => {
  const groupId = await createGroup();
  for (const body of ['one', 'two', 'three'])
    await service.repository.saveMessage(1, groupId, body);
  const recent = (await http.get(`/groups/${groupId}/messages?limit=2`).set(auth(1)).expect(200))
    .body;
  assert.deepEqual(
    recent.messages.map((message) => message.body),
    ['two', 'three'],
  );
  assert.equal(recent.nextBefore, 2);
  const earlier = (
    await http
      .get(`/groups/${groupId}/messages?limit=2&before=${recent.nextBefore}`)
      .set(auth(1))
      .expect(200)
  ).body;
  assert.deepEqual(
    earlier.messages.map((message) => message.body),
    ['one'],
  );
  assert.equal(earlier.nextBefore, null);
  for (const query of ['limit=101', 'limit=0', 'before=no', 'before=0']) {
    await http.get(`/groups/${groupId}/messages?${query}`).set(auth(1)).expect(400);
  }
});

test('chat cannot switch identities and expired sessions are disconnected', async () => {
  const socket = await newSocket(1);
  const disconnected = once(socket, 'disconnect', { signal: AbortSignal.timeout(5000) });
  const result = await emit(socket, 'authenticate', { token: token(2) });
  assert.match(result.error, /Invalid/);
  await disconnected;
  const expiring = await newSocket();
  const expired = once(expiring, 'disconnect', { signal: AbortSignal.timeout(5000) });
  await emit(expiring, 'authenticate', { token: token(1, { expiresIn: 1 }) });
  await expired;
});

test('group call token has the correct identity, exact room grant, signature, and short expiration', async () => {
  const groupId = await createGroup();
  const response = (
    await http
      .post('/call/token')
      .set(auth(1))
      .send({ roomName: `group-${groupId}-call` })
      .expect(200)
  ).body;
  assert.deepEqual(Object.keys(response).sort(), ['roomName', 'token']);
  const payload = jwt.verify(response.token, videoSecret, { issuer: 'test-key' });
  assert.equal(payload.sub, '1');
  assert.equal(payload.video.room, `group-${groupId}-call`);
  assert.equal(payload.video.roomJoin, true);
  assert.equal(payload.video.roomAdmin, undefined);
  assert.ok(payload.exp * 1000 - Date.now() <= 600000);
  await http
    .post('/call/token')
    .set(auth(2))
    .send({ roomName: `group-${groupId}-call` })
    .expect(403);
  await http.post('/call/token').set(auth(1)).send({ roomName: 'group-999-call' }).expect(403);
});

test('direct calls require canonical room names and accepted friendships between their two participants', async () => {
  const roomName = 'direct-1-2-call';
  await http.post('/call/token').set(auth(1)).send({ roomName }).expect(403);
  await http.post('/friends/request').set(auth(1)).send({ addresseeId: 2 }).expect(200);
  await http.post('/call/token').set(auth(1)).send({ roomName }).expect(403);
  await http.post('/friends/accept').set(auth(2)).send({ friendshipId: 1 }).expect(200);
  for (const userId of [1, 2])
    await http.post('/call/token').set(auth(userId)).send({ roomName }).expect(200);
  await http.post('/call/token').set(auth(3)).send({ roomName }).expect(403);
  for (const room of [
    'direct-2-1-call',
    'direct-1-1-call',
    'group-1-call-extra',
    'arbitrary',
    'group-0-call',
    null,
  ]) {
    await http.post('/call/token').set(auth(1)).send({ roomName: room }).expect(400);
  }
});

test('call configuration exposes only the public connection URL, never provider credentials', async () => {
  await http.get('/call/config').expect(401);
  assert.deepEqual((await http.get('/call/config').set(auth(1)).expect(200)).body, {
    provider: 'livekit',
    url: 'wss://media.example.test',
    localUrl: '',
    configured: true,
  });
});

test('call invitations enforce membership and notify only other room participants', async () => {
  const groupId = await createGroup();
  const caller = await newSocket(1);
  const callee = await newSocket(2);
  const outsider = await newSocket(3);
  const unrelated = [];
  outsider.on('call-incoming', (invite) => unrelated.push(invite));
  caller.on('call-incoming', (invite) => unrelated.push(invite));
  // A group with no other members must not accidentally broadcast globally.
  await http
    .post('/call/invite')
    .set(auth(1))
    .send({ roomName: `group-${groupId}-call`, kind: 'audio' })
    .expect(200);
  await http.post(`/groups/${groupId}/join`).set(auth(2)).expect(200);
  const incoming = once(callee, 'call-incoming', { signal: AbortSignal.timeout(5000) });
  await http
    .post('/call/invite')
    .set(auth(1))
    .send({ roomName: `group-${groupId}-call`, kind: 'video', fromUserId: 999 })
    .expect(200);
  assert.deepEqual((await incoming)[0], {
    roomName: `group-${groupId}-call`,
    kind: 'video',
    fromUserId: 1,
    groupId,
  });
  await http
    .post('/call/invite')
    .set(auth(3))
    .send({ roomName: `group-${groupId}-call`, kind: 'audio' })
    .expect(403);
  await http
    .post('/call/invite')
    .set(auth(1))
    .send({ roomName: `group-${groupId}-call`, kind: 'invalid' })
    .expect(400);
  await http
    .post('/call/invite')
    .set(auth(1))
    .send({ roomName: 'direct-1-2-call', kind: 'audio' })
    .expect(403);
  await emit(outsider, 'join-group', { groupId: 999 });
  assert.equal(unrelated.length, 0);
});

test('missing call credentials return 503 after authorization, while groups still work', async () => {
  const { issueCallToken } = require('../src/calls');
  const groupId = await createGroup();
  await assert.rejects(
    issueCallToken(
      service.repository,
      { videoKey: '', videoSecret: '' },
      1,
      `group-${groupId}-call`,
    ),
    { status: 503 },
  );
  await assert.rejects(
    issueCallToken(
      service.repository,
      { videoKey: '', videoSecret: '' },
      2,
      `group-${groupId}-call`,
    ),
    { status: 403 },
  );
});

test('a failed group membership insert rolls back the newly created group', async () => {
  const { SocialRepository } = require('../src/repository');
  const failingPool = {
    async connect() {
      const client = await pool.connect();
      return {
        async query(sql, values) {
          if (sql.startsWith('INSERT INTO group_members'))
            throw new Error('Simulated membership failure');
          return client.query(sql, values);
        },
        release() {
          client.release();
        },
      };
    },
  };
  await assert.rejects(
    new SocialRepository(failingPool).createGroup(1, 'Must roll back'),
    /Simulated/,
  );
  assert.equal((await pool.query('SELECT * FROM groups')).rowCount, 0);
});

test('schema setup can run again without deleting existing data', async () => {
  await createGroup();
  await migrate(pool);
  assert.equal((await pool.query('SELECT * FROM groups')).rowCount, 1);
});

test('configuration rejects missing secrets, invalid origins, and excessive call lifetimes', () => {
  assert.throws(() => loadConfig({}), /DATABASE_URL/);
  assert.throws(() => loadConfig({ DATABASE_URL: 'x', JWT_SECRET: 'short' }), /JWT_SECRET/);
  const valid = { DATABASE_URL: 'x', JWT_SECRET: secret };
  assert.throws(() => loadConfig({ ...valid, ALLOWED_ORIGINS: '*' }));
  assert.throws(() => loadConfig({ ...valid, ALLOWED_ORIGINS: 'https://example.com/path' }));
  assert.throws(() => loadConfig({ ...valid, AUTO_MIGRATE: 'yes' }));
  assert.throws(() => loadConfig({ ...valid, CALL_TOKEN_TTL_SECONDS: '601' }));
  assert.equal(loadConfig(valid).port, 3004);
  assert.throws(() => loadConfig({ ...valid, TLS_CERT_FILE: '/cert.pem' }), /together/);
  assert.throws(
    () => loadConfig({ ...valid, TLS_CERT_FILE: '/cert.pem', TLS_KEY_FILE: '/key.pem' }),
    /TLS_SERVER_NAME/,
  );
  assert.equal(
    loadConfig({
      ...valid,
      TLS_CERT_FILE: '/cert.pem',
      TLS_KEY_FILE: '/key.pem',
      TLS_SERVER_NAME: 'api.example.com',
    }).tls.serverName,
    'api.example.com',
  );
});

async function becomeFriends(firstId = 1, secondId = 2) {
  await http
    .post('/friends/request')
    .set(auth(firstId))
    .send({ addresseeId: secondId })
    .expect(200);
  const incoming = (await http.get('/friends/requests').set(auth(secondId)).expect(200)).body;
  await http
    .post('/friends/accept')
    .set(auth(secondId))
    .send({ friendshipId: incoming[0].id })
    .expect(200);
}

test("connections exposes only the caller's friends and shared-group relationships", async () => {
  await becomeFriends();
  const groupId = await createGroup();
  await http.post(`/groups/${groupId}/join`).set(auth(3)).expect(200);
  const privateGroup = await createGroup(4, 'Unrelated group');
  assert.deepEqual((await http.get('/connections').set(auth(1)).expect(200)).body, {
    userId: 1,
    friendIds: [2],
    groups: [{ id: groupId, name: 'Biology study group', memberIds: [1, 3] }],
    connectedUserIds: [2, 3],
  });
  assert.deepEqual((await http.get('/connections').set(auth(5)).expect(200)).body, {
    userId: 5,
    friendIds: [],
    groups: [],
    connectedUserIds: [],
  });
  assert.notEqual(groupId, privateGroup);
  assert.deepEqual((await http.get('/me').set(auth(1)).expect(200)).body, { id: 1 });
});

test('teach-back is a persistent topic-based feature with private invitations and recipient acceptance', async () => {
  await becomeFriends();
  const first = await newSocket(1);
  const second = await newSocket(2);
  const incoming = once(second, 'teach-back-request', { signal: AbortSignal.timeout(5000) });
  const created = (
    await http
      .post('/teach-back/requests')
      .set(auth(1))
      .send({ recipientId: 2, topic: 'Krebs cycle', kind: 'video', requesterId: 999 })
      .expect(201)
  ).body;
  assert.equal(created.requesterId, 1);
  assert.equal(created.recipientId, 2);
  assert.equal(created.status, 'pending');
  assert.equal(created.topic, 'Krebs cycle');
  assert.equal(created.roomName, `teach-back-${created.id}-call`);
  assert.deepEqual((await incoming)[0], { request: created });
  const listed = (
    await http
      .get('/teach-back/requests?direction=incoming&status=pending')
      .set(auth(2))
      .expect(200)
  ).body;
  assert.deepEqual(listed.requests, [created]);
  await http.post(`/teach-back/requests/${created.id}/token`).set(auth(1)).expect(403);
  await http.post(`/teach-back/requests/${created.id}/accept`).set(auth(1)).expect(403);
  const updated = once(first, 'teach-back-updated', { signal: AbortSignal.timeout(5000) });
  const accepted = (
    await http.post(`/teach-back/requests/${created.id}/accept`).set(auth(2)).expect(200)
  ).body;
  assert.equal(accepted.status, 'accepted');
  assert.equal((await updated)[0].request.status, 'accepted');
  for (const userId of [1, 2]) {
    const result = (
      await http.post(`/teach-back/requests/${created.id}/token`).set(auth(userId)).expect(200)
    ).body;
    const payload = jwt.verify(result.token, videoSecret);
    assert.equal(payload.sub, String(userId));
    assert.equal(payload.video.room, created.roomName);
  }
  await http.post(`/teach-back/requests/${created.id}/token`).set(auth(3)).expect(403);
});

test('teach-back requests require an existing social connection and validate recipient/topic/kind', async () => {
  await http
    .post('/teach-back/requests')
    .set(auth(1))
    .send({ recipientId: 2, topic: 'Biology' })
    .expect(403);
  await http
    .post('/teach-back/requests')
    .set(auth(1))
    .send({ recipientId: 1, topic: 'Biology' })
    .expect(400);
  for (const body of [
    { recipientId: '2', topic: 'Biology' },
    { recipientId: 2, topic: '' },
    { recipientId: 2, topic: 'x'.repeat(201) },
    { recipientId: 2, topic: 'Biology', kind: 'unknown' },
  ]) {
    await http.post('/teach-back/requests').set(auth(1)).send(body).expect(400);
  }
  const groupId = await createGroup();
  await http
    .post('/teach-back/requests')
    .set(auth(1))
    .send({ recipientId: 2, topic: 'Biology', groupId })
    .expect(403);
  await http.post(`/groups/${groupId}/join`).set(auth(2)).expect(200);
  const created = (
    await http
      .post('/teach-back/requests')
      .set(auth(1))
      .send({ recipientId: 2, topic: 'Biology', groupId })
      .expect(201)
  ).body;
  assert.equal(created.groupId, groupId);
  assert.equal(created.kind, 'audio');
  await http
    .post('/teach-back/requests')
    .set(auth(1))
    .send({ recipientId: 2, topic: ' biology ', groupId })
    .expect(409);
});

test('teach-back requests are visible only to their two participants, including within a larger group', async () => {
  const groupId = await createGroup();
  for (const userId of [2, 3])
    await http.post(`/groups/${groupId}/join`).set(auth(userId)).expect(200);
  const created = (
    await http
      .post('/teach-back/requests')
      .set(auth(1))
      .send({ recipientId: 2, topic: 'Cell division', groupId })
      .expect(201)
  ).body;
  await http.get(`/teach-back/requests/${created.id}`).set(auth(3)).expect(404);
  await http.post(`/teach-back/requests/${created.id}/accept`).set(auth(3)).expect(404);
  assert.deepEqual((await http.get('/teach-back/requests').set(auth(3))).body.requests, []);
  await http.post(`/teach-back/requests/${created.id}/accept`).set(auth(2)).expect(200);
  const second = await newSocket(2);
  const invite = once(second, 'call-incoming', { signal: AbortSignal.timeout(5000) });
  await http
    .post('/call/invite')
    .set(auth(1))
    .send({ roomName: created.roomName, kind: 'audio' })
    .expect(200);
  assert.equal((await invite)[0].teachBackRequestId, created.id);
  await http.post('/call/token').set(auth(3)).send({ roomName: created.roomName }).expect(403);
});

test('teach-back decline, cancellation, and completion enforce roles and terminal states', async () => {
  await becomeFriends();
  async function create(topic) {
    return (
      await http
        .post('/teach-back/requests')
        .set(auth(1))
        .send({ recipientId: 2, topic })
        .expect(201)
    ).body;
  }
  const declined = await create('Decline example');
  await http.post(`/teach-back/requests/${declined.id}/decline`).set(auth(1)).expect(403);
  assert.equal(
    (await http.post(`/teach-back/requests/${declined.id}/decline`).set(auth(2)).expect(200)).body
      .status,
    'declined',
  );
  await http.post(`/teach-back/requests/${declined.id}/accept`).set(auth(2)).expect(409);
  const cancelled = await create('Cancel example');
  await http.post(`/teach-back/requests/${cancelled.id}/cancel`).set(auth(2)).expect(403);
  assert.equal(
    (await http.post(`/teach-back/requests/${cancelled.id}/cancel`).set(auth(1)).expect(200)).body
      .status,
    'cancelled',
  );
  const completed = await create('Complete example');
  await http.post(`/teach-back/requests/${completed.id}/complete`).set(auth(1)).expect(409);
  await http.post(`/teach-back/requests/${completed.id}/accept`).set(auth(2)).expect(200);
  assert.equal(
    (await http.post(`/teach-back/requests/${completed.id}/complete`).set(auth(1)).expect(200)).body
      .status,
    'completed',
  );
  await http.post(`/teach-back/requests/${completed.id}/token`).set(auth(2)).expect(403);
});

test('expired teach-back requests cannot be accepted and pagination preserves participant privacy', async () => {
  await becomeFriends();
  const first = (
    await http
      .post('/teach-back/requests')
      .set(auth(1))
      .send({ recipientId: 2, topic: 'First' })
      .expect(201)
  ).body;
  await pool.query(
    "UPDATE teach_back_requests SET expires_at = now() - INTERVAL '1 second' WHERE id = $1",
    [first.id],
  );
  await http.post(`/teach-back/requests/${first.id}/accept`).set(auth(2)).expect(409);
  assert.equal(
    (await http.get(`/teach-back/requests/${first.id}`).set(auth(1))).body.status,
    'expired',
  );
  await http
    .post('/teach-back/requests')
    .set(auth(1))
    .send({ recipientId: 2, topic: 'Second' })
    .expect(201);
  const recent = (await http.get('/teach-back/requests?direction=outgoing&limit=1').set(auth(1)))
    .body;
  assert.equal(recent.requests.length, 1);
  assert.equal(recent.requests[0].topic, 'Second');
  const earlier = (
    await http.get(`/teach-back/requests?limit=1&before=${recent.nextBefore}`).set(auth(1))
  ).body;
  assert.equal(earlier.requests[0].topic, 'First');
  for (const query of ['direction=invalid', 'status=invalid', 'limit=101', 'before=0'])
    await http.get(`/teach-back/requests?${query}`).set(auth(1)).expect(400);
});

test('accounts-service RS256 tokens authenticate HTTP and Socket.IO', async () => {
  const keys = generateKeyPairSync('rsa', {
    modulusLength: 2048,
    publicKeyEncoding: { type: 'spki', format: 'pem' },
    privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
  });
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'recallmind-auth-test-'));
  const publicKeyFile = path.join(directory, 'public.pem');
  fs.writeFileSync(publicKeyFile, keys.publicKey);
  let rsaService;
  let socket;
  try {
    const config = loadConfig({
      DATABASE_URL: 'postgresql://unused/test',
      JWT_ALGORITHM: 'RS256',
      JWT_PUBLIC_KEY_FILE: publicKeyFile,
    });
    assert.equal(config.jwtSecret, undefined);
    rsaService = createApplication({ pool, config });
    await new Promise((resolve) => rsaService.server.listen(0, '127.0.0.1', resolve));
    const api = request(rsaService.server);
    const accessToken = jwt.sign({ sub: '42', userId: 999 }, keys.privateKey, {
      algorithm: 'RS256',
      expiresIn: '1h',
    });
    assert.deepEqual(
      (await api.get('/me').set('Authorization', `Bearer ${accessToken}`).expect(200)).body,
      { id: 42 },
    );
    assert.equal(
      (await api.get('/connections').set('Authorization', `Bearer ${accessToken}`).expect(200)).body
        .userId,
      42,
    );
    for (const value of [
      token(42),
      jwt.sign({ userId: 42 }, keys.privateKey, { algorithm: 'RS256', expiresIn: '1h' }),
      jwt.sign({ sub: 'not-numeric' }, keys.privateKey, { algorithm: 'RS256', expiresIn: '1h' }),
      jwt.sign({ sub: '42' }, keys.privateKey, { algorithm: 'RS256', expiresIn: -1 }),
      jwt.sign({ sub: '42' }, keys.privateKey, { algorithm: 'RS256' }),
    ])
      await api.get('/me').set('Authorization', `Bearer ${value}`).expect(401);
    socket = connectSocket(`http://127.0.0.1:${rsaService.server.address().port}`, {
      transports: ['websocket'],
      forceNew: true,
      reconnection: false,
    });
    await once(socket, 'connect', { signal: AbortSignal.timeout(5000) });
    const authenticated = once(socket, 'authenticated', { signal: AbortSignal.timeout(5000) });
    socket.emit('authenticate', { token: accessToken });
    assert.deepEqual((await authenticated)[0], { userId: 42 });
  } finally {
    socket?.disconnect();
    if (rsaService) await new Promise((resolve) => rsaService.io.close(resolve));
    fs.unlinkSync(publicKeyFile);
    fs.rmdirSync(directory);
  }
});

test('JWT algorithm and verification-key configuration is explicit', () => {
  assert.throws(
    () => loadConfig({ DATABASE_URL: 'x', JWT_ALGORITHM: 'RS256' }),
    /JWT_PUBLIC_KEY_FILE/,
  );
  assert.throws(
    () => loadConfig({ DATABASE_URL: 'x', JWT_ALGORITHM: 'none', JWT_SECRET: secret }),
    /JWT_ALGORITHM/,
  );
});
