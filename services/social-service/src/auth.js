const jwt = require('jsonwebtoken');
const { id } = require('./validation');

function createTokenVerifier(config) {
  const algorithm = config.jwtAlgorithm || 'HS256';
  const key = algorithm === 'RS256' ? config.jwtPublicKey : config.jwtSecret;
  return function verifyToken(token) {
    if (typeof token !== 'string' || !token) throw new Error('Invalid token');
    const payload = jwt.verify(token, key, { algorithms: [algorithm] });
    if (!payload || typeof payload !== 'object' || !Number.isInteger(payload.exp))
      throw new Error('A token expiry is required');
    const userId =
      algorithm === 'RS256' ? id(payload.sub, 'sub', true) : id(payload.userId, 'userId');
    return { userId, exp: payload.exp };
  };
}

module.exports = { createTokenVerifier };
