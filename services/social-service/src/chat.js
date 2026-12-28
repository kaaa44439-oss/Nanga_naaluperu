const { HttpError } = require('./errors');
const { id, text } = require('./validation');

function registerChat(io, repository, config, verifyToken) {
  io.on('connection', (socket) => {
    let expiryTimer;
    let events = 0;
    let windowStarted = Date.now();
    const authTimer = setTimeout(() => {
      socket.emit('auth-error', { error: 'Authentication timed out' });
      socket.disconnect(true);
    }, 10000);
    authTimer.unref();

    function consumeEvent() {
      if (Date.now() - windowStarted >= 60000) {
        windowStarted = Date.now();
        events = 0;
      }
      if (++events > 120) throw new HttpError(429, 'Too many chat events; try again shortly');
    }

    function authenticateIdentity() {
      if (!socket.data.token) throw new HttpError(401, 'Authenticate before using chat');
      try {
        const payload = verifyToken(socket.data.token);
        if (id(payload.userId, 'userId') !== socket.data.userId) throw new Error();
        return payload.userId;
      } catch {
        throw new HttpError(401, 'Invalid or expired token');
      }
    }

    socket.on('authenticate', (data, ack) => {
      try {
        consumeEvent();
        if (!data || typeof data.token !== 'string') throw new Error();
        const payload = verifyToken(data.token);
        const userId = id(payload.userId, 'userId');
        // A socket may refresh its token, but cannot become a different user.
        if (socket.data.userId && socket.data.userId !== userId) throw new Error();
        socket.data.userId = userId;
        socket.data.token = data.token;
        socket.join(`user:${userId}`);
        clearTimeout(authTimer);
        clearTimeout(expiryTimer);
        if (Number.isFinite(payload.exp)) {
          expiryTimer = setTimeout(
            () => {
              socket.emit('auth-error', { error: 'Invalid or expired token' });
              socket.disconnect(true);
            },
            Math.min(Math.max(0, payload.exp * 1000 - Date.now()), 2147483647),
          );
          expiryTimer.unref();
        }
        socket.emit('authenticated', { userId });
        if (typeof ack === 'function') ack({ userId });
      } catch (error) {
        const response = {
          error: error.status === 429 ? error.message : 'Invalid or expired token',
        };
        socket.emit('auth-error', response);
        if (typeof ack === 'function') ack(response);
        if (socket.data.userId) socket.disconnect(true);
      }
    });

    function handle(eventName, handler) {
      socket.on(eventName, async (data, ack) => {
        try {
          consumeEvent();
          const userId = authenticateIdentity();
          await handler(data || {}, userId);
          if (typeof ack === 'function') ack({ ok: true });
        } catch (error) {
          const response = {
            error: error instanceof HttpError ? error.message : 'Unable to process chat event',
            status: error instanceof HttpError ? error.status : 500,
          };
          if (response.status === 500)
            console.error('Chat operation failed', { code: error.code || 'INTERNAL' });
          socket.emit('chat-error', response);
          if (typeof ack === 'function') ack(response);
          if (response.status === 401 && socket.data.userId) socket.disconnect(true);
        }
      });
    }

    handle('join-group', async (data, userId) => {
      const groupId = id(data.groupId, 'groupId');
      await repository.requireMembership(userId, groupId);
      // The DB lookup can outlive a disconnect or token expiration.
      authenticateIdentity();
      if (socket.connected) await socket.join(`group:${groupId}`);
    });

    handle('send-message', async (data, userId) => {
      const groupId = id(data.groupId, 'groupId');
      const body = text(data.body, 'body', 4000);
      if (!socket.rooms.has(`group:${groupId}`))
        throw new HttpError(403, 'Join this chat room before sending');
      const message = await repository.saveMessage(userId, groupId, body);
      // Broadcast only after the database insert succeeds.
      io.to(`group:${groupId}`).emit('new-message', message);
    });

    socket.on('disconnect', () => {
      clearTimeout(authTimer);
      clearTimeout(expiryTimer);
    });
  });
}

module.exports = { registerChat };
