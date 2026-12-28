function createRequireAuth(verifyToken) {
  return function requireAuth(req, res, next) {
    const header = req.headers.authorization;
    if (!header) return res.status(401).json({ error: 'No token provided' });
    const match = /^Bearer (\S+)$/.exec(header);
    if (!match) return res.status(401).json({ error: 'Invalid or expired token' });
    try {
      req.userId = verifyToken(match[1]).userId;
      next();
    } catch {
      res.status(401).json({ error: 'Invalid or expired token' });
    }
  };
}
module.exports = { createRequireAuth };
