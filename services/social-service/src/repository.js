const { HttpError } = require('./errors');

class SocialRepository {
  constructor(pool) {
    this.pool = pool;
  }

  async requestFriend(userId, addresseeId) {
    if (userId === addresseeId)
      throw new HttpError(400, 'You cannot send a friend request to yourself');
    try {
      const result = await this.pool.query(
        'INSERT INTO friendships (requester_id, addressee_id) VALUES ($1, $2) RETURNING id, requester_id, addressee_id, status',
        [userId, addresseeId],
      );
      return result.rows[0];
    } catch (error) {
      if (error.code === '23505')
        throw new HttpError(409, 'A friendship or pending request already exists');
      throw error;
    }
  }

  async acceptFriend(userId, friendshipId) {
    const result = await this.pool.query(
      "UPDATE friendships SET status = 'accepted' WHERE id = $1 AND addressee_id = $2 AND status = 'pending' RETURNING id, requester_id, addressee_id, status",
      [friendshipId, userId],
    );
    if (!result.rowCount) throw new HttpError(404, 'No pending request addressed to you');
    return result.rows[0];
  }

  async friends(userId) {
    const result = await this.pool.query(
      "SELECT id, requester_id, addressee_id, status FROM friendships WHERE status = 'accepted' AND (requester_id = $1 OR addressee_id = $1) ORDER BY id",
      [userId],
    );
    return result.rows;
  }

  async incomingRequests(userId) {
    const result = await this.pool.query(
      "SELECT id, requester_id, addressee_id, status FROM friendships WHERE addressee_id = $1 AND status = 'pending' ORDER BY id",
      [userId],
    );
    return result.rows;
  }

  async outgoingRequests(userId) {
    const result = await this.pool.query(
      "SELECT id, requester_id, addressee_id, status FROM friendships WHERE requester_id = $1 AND status = 'pending' ORDER BY id",
      [userId],
    );
    return result.rows;
  }

  async areFriends(firstId, secondId) {
    const result = await this.pool.query(
      "SELECT 1 FROM friendships WHERE status = 'accepted' AND ((requester_id = $1 AND addressee_id = $2) OR (requester_id = $2 AND addressee_id = $1))",
      [firstId, secondId],
    );
    return result.rowCount > 0;
  }

  async connections(userId) {
    const friendships = await this.friends(userId);
    const result = await this.pool.query(
      'SELECT g.id, g.name, array_agg(gm.user_id ORDER BY gm.user_id) AS member_ids FROM groups g JOIN group_members me ON me.group_id = g.id AND me.user_id = $1 JOIN group_members gm ON gm.group_id = g.id GROUP BY g.id, g.name ORDER BY g.id',
      [userId],
    );
    const friendIds = friendships
      .map((row) => (row.requester_id === userId ? row.addressee_id : row.requester_id))
      .sort((a, b) => a - b);
    const groups = result.rows.map((row) => ({
      id: row.id,
      name: row.name,
      memberIds: row.member_ids,
    }));
    const connectedUserIds = [
      ...new Set([...friendIds, ...groups.flatMap((group) => group.memberIds)]),
    ]
      .filter((id) => id !== userId)
      .sort((a, b) => a - b);
    return { userId, friendIds, groups, connectedUserIds };
  }

  async createGroup(userId, name) {
    const client = await this.pool.connect();
    try {
      await client.query('BEGIN');
      const result = await client.query(
        'INSERT INTO groups (name, created_by) VALUES ($1, $2) RETURNING id',
        [name, userId],
      );
      const groupId = result.rows[0].id;
      await client.query('INSERT INTO group_members (group_id, user_id) VALUES ($1, $2)', [
        groupId,
        userId,
      ]);
      await client.query('COMMIT');
      return groupId;
    } catch (error) {
      await client.query('ROLLBACK');
      throw error;
    } finally {
      client.release();
    }
  }

  async joinGroup(userId, groupId) {
    const result = await this.pool.query(
      'INSERT INTO group_members (group_id, user_id) SELECT id, $2 FROM groups WHERE id = $1 ON CONFLICT DO NOTHING RETURNING group_id',
      [groupId, userId],
    );
    if (!result.rowCount) {
      const existing = await this.pool.query('SELECT 1 FROM groups WHERE id = $1', [groupId]);
      if (!existing.rowCount) throw new HttpError(404, 'Group does not exist');
    }
  }

  async requireMembership(userId, groupId) {
    const result = await this.pool.query(
      'SELECT EXISTS(SELECT 1 FROM group_members WHERE group_id = $1 AND user_id = $2) AS member, EXISTS(SELECT 1 FROM groups WHERE id = $1) AS present',
      [groupId, userId],
    );
    if (!result.rows[0].present) throw new HttpError(404, 'Group does not exist');
    if (!result.rows[0].member) throw new HttpError(403, 'You are not a member of this group');
  }

  async members(userId, groupId) {
    await this.requireMembership(userId, groupId);
    const result = await this.pool.query(
      'SELECT user_id FROM group_members WHERE group_id = $1 ORDER BY user_id',
      [groupId],
    );
    return result.rows.map((row) => row.user_id);
  }

  async groups(userId) {
    const result = await this.pool.query(
      'SELECT g.id, g.name, g.created_by FROM groups g JOIN group_members gm ON gm.group_id = g.id WHERE gm.user_id = $1 ORDER BY g.id',
      [userId],
    );
    return result.rows;
  }

  async saveMessage(userId, groupId, body) {
    await this.requireMembership(userId, groupId);
    const result = await this.pool.query(
      'INSERT INTO messages (group_id, user_id, body) VALUES ($1, $2, $3) RETURNING group_id, user_id, body, sent_at',
      [groupId, userId, body],
    );
    return this.message(result.rows[0]);
  }

  message(row) {
    return {
      groupId: row.group_id,
      userId: row.user_id,
      body: row.body,
      sentAt: new Date(row.sent_at).toISOString(),
    };
  }

  async history(userId, groupId, before, limit) {
    await this.requireMembership(userId, groupId);
    const result = await this.pool.query(
      'SELECT id, group_id, user_id, body, sent_at FROM messages WHERE group_id = $1 AND ($2::integer IS NULL OR id < $2) ORDER BY id DESC LIMIT $3',
      [groupId, before, limit + 1],
    );
    const hasMore = result.rows.length > limit;
    const page = result.rows.slice(0, limit);
    return {
      messages: page.map((row) => ({ id: row.id, ...this.message(row) })).reverse(),
      nextBefore: hasMore ? page.at(-1).id : null,
    };
  }
}

module.exports = { SocialRepository };
