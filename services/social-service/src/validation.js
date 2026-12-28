const { HttpError } = require('./errors');

function id(value, name = 'id', allowString = false) {
  if (allowString && typeof value === 'string' && /^[1-9]\d*$/.test(value)) value = Number(value);
  if (!Number.isInteger(value) || value < 1 || value > 2147483647) {
    throw new HttpError(400, `${name} must be a positive 32-bit integer`);
  }
  return value;
}

function text(value, name, maxLength) {
  if (typeof value !== 'string' || !value.trim() || value.trim().length > maxLength) {
    throw new HttpError(400, `${name} must contain 1 to ${maxLength} characters`);
  }
  return value.trim();
}

function requireUserId(req, res, next) {
  try {
    id(req.userId, 'userId');
    if (!/^Bearer \S+$/.test(req.headers.authorization || '')) throw new Error();
    next();
  } catch {
    res.status(401).json({ error: 'Invalid or expired token' });
  }
}

module.exports = { id, text, requireUserId };
