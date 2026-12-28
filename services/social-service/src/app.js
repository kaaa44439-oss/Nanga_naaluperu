const express = require('express');
const cors = require('cors');
const { rateLimit } = require('express-rate-limit');
const http = require('node:http');
const https = require('node:https');
const fs = require('node:fs');
const { Server } = require('socket.io');
const { createRequireAuth } = require('./middleware');
const { createTokenVerifier } = require('./auth');
const { requireUserId, id, text } = require('./validation');
const { HttpError, errorHandler } = require('./errors');
const { SocialRepository } = require('./repository');
const { issueCallToken, authorizeCallRoom } = require('./calls');
const { registerChat } = require('./chat');
const { TeachBackRepository, states: teachBackStates } = require('./teach-back');

function createApplication({ pool, config }) {
  const app = express();
  const verifyToken = createTokenVerifier(config);
  const requireAuth = createRequireAuth(verifyToken);
  const repository = new SocialRepository(pool);
  const teachBack = new TeachBackRepository(pool, repository);
  app.disable('x-powered-by');
  app.set('trust proxy', config.trustProxyHops || false);
  app.use((req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'no-referrer');
    if (req.secure) res.setHeader('Strict-Transport-Security', 'max-age=31536000');
    next();
  });
  app.use(
    cors({
      origin: (origin, callback) => {
        if (!origin || config.origins.includes(origin)) return callback(null, true);
        callback(new HttpError(403, 'Origin is not allowed'));
      },
    }),
  );
  app.use(express.json({ limit: '32kb' }));

  app.get('/health', (req, res) => res.json({ status: 'ok', service: 'social-service' }));
  app.get('/ready', async (req, res) => {
    try {
      await pool.query('SELECT 1');
      res.json({ status: 'ready' });
    } catch {
      res.status(503).json({ error: 'Database is unavailable' });
    }
  });

  const api = express.Router();
  const apiLimiter = rateLimit({
    windowMs: 60000,
    limit: 120,
    standardHeaders: 'draft-8',
    legacyHeaders: false,
    message: { error: 'Too many requests; try again shortly' },
  });
  api.use(apiLimiter);
  api.use(requireAuth, requireUserId);
  api.use((req, res, next) => {
    res.setHeader('Cache-Control', 'no-store');
    next();
  });
  api.get('/me', (req, res) => res.json({ id: req.userId }));
  api.get('/connections', async (req, res) => res.json(await repository.connections(req.userId)));

  api.post('/teach-back/requests', async (req, res) => {
    const kind = req.body?.kind ?? 'audio';
    if (!['audio', 'video'].includes(kind)) throw new HttpError(400, 'kind must be audio or video');
    const request = await teachBack.create(req.userId, {
      recipientId: id(req.body?.recipientId, 'recipientId'),
      topic: text(req.body?.topic, 'topic', 200),
      groupId: req.body?.groupId == null ? null : id(req.body.groupId, 'groupId'),
      kind,
    });
    io.to(`user:${request.recipientId}`).emit('teach-back-request', { request });
    res.status(201).json(request);
  });
  api.get('/teach-back/requests', async (req, res) => {
    const direction = req.query.direction ?? 'all';
    const status = req.query.status ?? null;
    if (!['incoming', 'outgoing', 'all'].includes(direction))
      throw new HttpError(400, 'Invalid teach-back request direction');
    if (status !== null && !teachBackStates.includes(status))
      throw new HttpError(400, 'Invalid teach-back request status');
    const before = req.query.before === undefined ? null : id(req.query.before, 'before', true);
    const limit = req.query.limit === undefined ? 50 : id(req.query.limit, 'limit', true);
    if (limit > 100) throw new HttpError(400, 'limit must be between 1 and 100');
    res.json(await teachBack.list(req.userId, { direction, status, before, limit }));
  });
  api.get('/teach-back/requests/:id', async (req, res) =>
    res.json(await teachBack.get(req.userId, id(req.params.id, 'requestId', true))),
  );
  for (const action of ['accept', 'decline', 'cancel', 'complete']) {
    api.post(`/teach-back/requests/:id/${action}`, async (req, res) => {
      const request = await teachBack.transition(
        req.userId,
        id(req.params.id, 'requestId', true),
        action,
      );
      io.to(`user:${request.requesterId}`)
        .to(`user:${request.recipientId}`)
        .emit('teach-back-updated', { request });
      res.json(request);
    });
  }
  api.post('/teach-back/requests/:id/token', async (req, res) => {
    const requestId = id(req.params.id, 'requestId', true);
    res.json(await issueCallToken(repository, config, req.userId, `teach-back-${requestId}-call`));
  });

  api.post('/friends/request', async (req, res) => {
    const friendship = await repository.requestFriend(
      req.userId,
      id(req.body?.addresseeId, 'addresseeId'),
    );
    io.to(`user:${friendship.requester_id}`)
      .to(`user:${friendship.addressee_id}`)
      .emit('friends-updated', {});
    res.json({ ok: true });
  });
  api.post('/friends/accept', async (req, res) => {
    const friendship = await repository.acceptFriend(
      req.userId,
      id(req.body?.friendshipId, 'friendshipId'),
    );
    io.to(`user:${friendship.requester_id}`)
      .to(`user:${friendship.addressee_id}`)
      .emit('friends-updated', {});
    res.json({ ok: true });
  });
  api.get('/friends', async (req, res) => res.json(await repository.friends(req.userId)));
  api.get('/friends/requests', async (req, res) =>
    res.json(await repository.incomingRequests(req.userId)),
  );
  api.get('/friends/requests/sent', async (req, res) =>
    res.json(await repository.outgoingRequests(req.userId)),
  );

  api.post('/groups', async (req, res) => {
    const groupId = await repository.createGroup(req.userId, text(req.body?.name, 'name', 120));
    res.json({ id: groupId });
  });
  api.get('/groups', async (req, res) => res.json(await repository.groups(req.userId)));
  api.post('/groups/:id/join', async (req, res) => {
    await repository.joinGroup(req.userId, id(req.params.id, 'groupId', true));
    res.json({ ok: true });
  });
  api.get('/groups/:id', async (req, res) => {
    res.json({ members: await repository.members(req.userId, id(req.params.id, 'groupId', true)) });
  });
  api.get('/groups/:id/messages', async (req, res) => {
    const groupId = id(req.params.id, 'groupId', true);
    const before = req.query.before === undefined ? null : id(req.query.before, 'before', true);
    const limit = req.query.limit === undefined ? 50 : id(req.query.limit, 'limit', true);
    if (limit > 100) throw new HttpError(400, 'limit must be between 1 and 100');
    res.json(await repository.history(req.userId, groupId, before, limit));
  });
  api.post('/call/token', async (req, res) => {
    res.json(await issueCallToken(repository, config, req.userId, req.body?.roomName));
  });
  api.get('/call/config', (req, res) => {
    res.json({
      provider: 'livekit',
      url: config.livekitUrl || '',
      localUrl: config.localLivekitUrl || '',
      configured: Boolean(config.videoKey && config.videoSecret && config.livekitUrl),
    });
  });
  api.post('/call/invite', async (req, res) => {
    const { roomName, kind } = req.body || {};
    if (!['audio', 'video'].includes(kind)) throw new HttpError(400, 'kind must be audio or video');
    const room = await authorizeCallRoom(repository, req.userId, roomName);
    const members =
      room.type === 'group'
        ? await repository.members(req.userId, room.groupId)
        : room.type === 'teach-back'
          ? [room.requesterId, room.recipientId]
          : [room.firstId, room.secondId];
    const recipients = members
      .filter((userId) => userId !== req.userId)
      .map((userId) => `user:${userId}`);
    if (recipients.length)
      io.to(recipients).emit('call-incoming', {
        roomName,
        kind,
        fromUserId: req.userId,
        groupId: room.groupId || null,
        ...(room.type === 'teach-back'
          ? { teachBackRequestId: room.requestId, topic: room.topic }
          : {}),
      });
    res.json({ ok: true });
  });

  app.use(api);
  app.use((req, res) => res.status(404).json({ error: 'Endpoint not found' }));
  app.use(errorHandler);

  const server = config.tls
    ? https.createServer(
        {
          cert: fs.readFileSync(config.tls.certFile),
          key: fs.readFileSync(config.tls.keyFile),
          minVersion: 'TLSv1.2',
        },
        app,
      )
    : http.createServer(app);
  const io = new Server(server, {
    serveClient: false,
    cors: { origin: config.origins, methods: ['GET', 'POST'] },
    maxHttpBufferSize: 32768,
    // Socket.IO's CORS option covers polling; check WebSocket origins too.
    allowRequest: (req, callback) =>
      callback(null, !req.headers.origin || config.origins.includes(req.headers.origin)),
  });
  registerChat(io, repository, config, verifyToken);
  return { app, server, io, repository, teachBack, apiLimiter };
}

module.exports = { createApplication };
