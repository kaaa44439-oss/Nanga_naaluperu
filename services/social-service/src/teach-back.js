const { HttpError } = require('./errors');

const states = ['pending', 'accepted', 'declined', 'cancelled', 'completed', 'expired'];

class TeachBackRepository {
  constructor(pool, social) {
    this.pool = pool;
    this.social = social;
  }

  format(row) {
    return {
      id: row.id,
      requesterId: row.requester_id,
      recipientId: row.recipient_id,
      topic: row.topic,
      groupId: row.group_id,
      kind: row.kind,
      status: row.status,
      roomName: `teach-back-${row.id}-call`,
      createdAt: new Date(row.created_at).toISOString(),
      updatedAt: new Date(row.updated_at).toISOString(),
      expiresAt: new Date(row.expires_at).toISOString(),
    };
  }

  async requireConnection(firstId, secondId, groupId) {
    if (groupId) {
      try {
        await this.social.requireMembership(firstId, groupId);
        await this.social.requireMembership(secondId, groupId);
      } catch (error) {
        if ([403, 404].includes(error.status))
          throw new HttpError(403, 'Both users must belong to this study group');
        throw error;
      }
    } else if (!(await this.social.areFriends(firstId, secondId))) {
      throw new HttpError(403, 'An accepted friendship or a shared group is required');
    }
  }

  async expirePending(userId) {
    await this.pool.query(
      "UPDATE teach_back_requests SET status = 'expired', updated_at = now() WHERE status = 'pending' AND expires_at <= now() AND (requester_id = $1 OR recipient_id = $1)",
      [userId],
    );
  }

  async create(userId, { recipientId, topic, groupId, kind }) {
    if (userId === recipientId) throw new HttpError(400, 'Choose another user for teach-back');
    await this.requireConnection(userId, recipientId, groupId);
    await this.expirePending(userId);
    try {
      const result = await this.pool.query(
        'INSERT INTO teach_back_requests (requester_id, recipient_id, topic, group_id, kind) VALUES ($1, $2, $3, $4, $5) RETURNING *',
        [userId, recipientId, topic, groupId, kind],
      );
      return this.format(result.rows[0]);
    } catch (error) {
      if (error.code === '23505')
        throw new HttpError(409, 'A pending teach-back request for this topic already exists');
      throw error;
    }
  }

  async get(userId, requestId) {
    await this.expirePending(userId);
    const result = await this.pool.query(
      'SELECT * FROM teach_back_requests WHERE id = $1 AND (requester_id = $2 OR recipient_id = $2)',
      [requestId, userId],
    );
    if (!result.rowCount) throw new HttpError(404, 'Teach-back request not found');
    return this.format(result.rows[0]);
  }

  async list(userId, { direction, status, before, limit }) {
    await this.expirePending(userId);
    const result = await this.pool.query(
      `SELECT * FROM teach_back_requests WHERE
       (($2 = 'incoming' AND recipient_id = $1) OR ($2 = 'outgoing' AND requester_id = $1) OR ($2 = 'all' AND (requester_id = $1 OR recipient_id = $1)))
       AND ($3::text IS NULL OR status = $3) AND ($4::integer IS NULL OR id < $4) ORDER BY id DESC LIMIT $5`,
      [userId, direction, status, before, limit + 1],
    );
    const rows = result.rows.slice(0, limit);
    return {
      requests: rows.map((row) => this.format(row)),
      nextBefore: result.rows.length > limit ? rows.at(-1).id : null,
    };
  }

  async transition(userId, requestId, action) {
    const current = await this.get(userId, requestId);
    const rules = {
      accept: { role: 'recipientId', allowed: ['pending'], next: 'accepted' },
      decline: { role: 'recipientId', allowed: ['pending'], next: 'declined' },
      cancel: { role: 'requesterId', allowed: ['pending', 'accepted'], next: 'cancelled' },
      complete: { role: null, allowed: ['accepted'], next: 'completed' },
    };
    const rule = rules[action];
    if (rule.role && current[rule.role] !== userId)
      throw new HttpError(403, 'You cannot perform this teach-back action');
    if (!rule.allowed.includes(current.status))
      throw new HttpError(409, 'This teach-back request is no longer in the required state');
    if (action === 'accept')
      await this.requireConnection(current.requesterId, current.recipientId, current.groupId);
    const result = await this.pool.query(
      "UPDATE teach_back_requests SET status = $1, updated_at = now() WHERE id = $2 AND status = ANY($3::text[]) AND (status <> 'pending' OR expires_at > now()) RETURNING *",
      [rule.next, requestId, rule.allowed],
    );
    if (!result.rowCount)
      throw new HttpError(409, 'The teach-back request changed; refresh and try again');
    return this.format(result.rows[0]);
  }

  async authorizeCall(userId, requestId) {
    let request;
    try {
      request = await this.get(userId, requestId);
    } catch (error) {
      if (error.status === 404) throw new HttpError(403, 'You cannot join this teach-back call');
      throw error;
    }
    if (request.status !== 'accepted')
      throw new HttpError(403, 'The teach-back request must be accepted before joining');
    await this.requireConnection(request.requesterId, request.recipientId, request.groupId);
    return request;
  }
}

module.exports = { TeachBackRepository, states };
