const { AccessToken } = require('livekit-server-sdk');
const { HttpError } = require('./errors');
const { id } = require('./validation');
const { TeachBackRepository } = require('./teach-back');

function parseRoom(roomName) {
  if (typeof roomName !== 'string') throw new HttpError(400, 'roomName is required');
  let match = /^group-([1-9]\d*)-call$/.exec(roomName);
  if (match) return { type: 'group', groupId: id(match[1], 'groupId', true) };
  match = /^teach-back-([1-9]\d*)-call$/.exec(roomName);
  if (match) return { type: 'teach-back', requestId: id(match[1], 'requestId', true) };
  match = /^direct-([1-9]\d*)-([1-9]\d*)-call$/.exec(roomName);
  if (match) {
    const firstId = id(match[1], 'first user ID', true);
    const secondId = id(match[2], 'second user ID', true);
    if (firstId < secondId) return { type: 'direct', firstId, secondId };
  }
  throw new HttpError(
    400,
    'Use group-<id>-call, direct-<smallerUserId>-<largerUserId>-call, or teach-back-<requestId>-call',
  );
}

async function authorizeCallRoom(repository, userId, roomName) {
  const room = parseRoom(roomName);
  if (room.type === 'teach-back') {
    const request = await new TeachBackRepository(repository.pool, repository).authorizeCall(
      userId,
      room.requestId,
    );
    return {
      ...room,
      requesterId: request.requesterId,
      recipientId: request.recipientId,
      groupId: request.groupId,
      topic: request.topic,
    };
  }
  if (room.type === 'group') {
    try {
      await repository.requireMembership(userId, room.groupId);
    } catch (error) {
      if ([403, 404].includes(error.status))
        throw new HttpError(403, 'You cannot join this call room');
      throw error;
    }
  } else if (
    ![room.firstId, room.secondId].includes(userId) ||
    !(await repository.areFriends(room.firstId, room.secondId))
  ) {
    throw new HttpError(403, 'An accepted friendship with the other participant is required');
  }
  return room;
}

async function issueCallToken(repository, config, userId, roomName) {
  await authorizeCallRoom(repository, userId, roomName);
  if (!config.videoKey || !config.videoSecret)
    throw new HttpError(503, 'Call provider is not configured');
  const accessToken = new AccessToken(config.videoKey, config.videoSecret, {
    identity: String(userId),
    ttl: config.callTokenTtl,
  });
  accessToken.addGrant({ roomJoin: true, room: roomName, canPublish: true, canSubscribe: true });
  return { token: await accessToken.toJwt(), roomName };
}

module.exports = { parseRoom, authorizeCallRoom, issueCallToken };
