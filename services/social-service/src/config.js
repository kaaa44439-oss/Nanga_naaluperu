const fs = require('node:fs');
const { createPublicKey } = require('node:crypto');

function positiveInteger(value, fallback, name, maximum) {
  const number = Number(value ?? fallback);
  if (!Number.isSafeInteger(number) || number < 1 || number > maximum) {
    throw new Error(`${name} must be an integer between 1 and ${maximum}`);
  }
  return number;
}

function loadConfig(env = process.env) {
  if (!env.DATABASE_URL) throw new Error('DATABASE_URL is required');
  const jwtAlgorithm = env.JWT_ALGORITHM || 'HS256';
  if (!['HS256', 'RS256'].includes(jwtAlgorithm))
    throw new Error('JWT_ALGORITHM must be HS256 or RS256');
  let jwtPublicKey;
  if (jwtAlgorithm === 'RS256') {
    if (!env.JWT_PUBLIC_KEY_FILE) throw new Error('JWT_PUBLIC_KEY_FILE is required for RS256');
    jwtPublicKey = fs.readFileSync(env.JWT_PUBLIC_KEY_FILE, 'utf8');
    if (createPublicKey(jwtPublicKey).asymmetricKeyType !== 'rsa')
      throw new Error('JWT_PUBLIC_KEY_FILE must contain an RSA public key');
  } else if (!env.JWT_SECRET || env.JWT_SECRET.length < 32) {
    throw new Error('JWT_SECRET must contain at least 32 characters for HS256');
  }
  if (!['true', 'false', undefined].includes(env.AUTO_MIGRATE)) {
    throw new Error('AUTO_MIGRATE must be true or false');
  }
  const trustProxyHops = Number(env.TRUST_PROXY_HOPS ?? 0);
  if (!Number.isInteger(trustProxyHops) || trustProxyHops < 0 || trustProxyHops > 3)
    throw new Error('TRUST_PROXY_HOPS must be between 0 and 3');
  if (Boolean(env.TLS_CERT_FILE) !== Boolean(env.TLS_KEY_FILE))
    throw new Error('TLS_CERT_FILE and TLS_KEY_FILE must be supplied together');
  if (env.TLS_CERT_FILE && !env.TLS_SERVER_NAME)
    throw new Error('TLS_SERVER_NAME is required for certificate-verified health checks');
  const origins = (env.ALLOWED_ORIGINS || 'http://localhost:3004')
    .split(',')
    .map((origin) => origin.trim())
    .filter(Boolean);
  for (const origin of origins) {
    const parsed = new URL(origin);
    if (!['http:', 'https:'].includes(parsed.protocol) || parsed.origin !== origin) {
      throw new Error('ALLOWED_ORIGINS must contain exact HTTP(S) origins');
    }
  }
  if (env.LIVEKIT_URL) {
    const url = new URL(env.LIVEKIT_URL);
    if (
      !['ws:', 'wss:'].includes(url.protocol) ||
      url.username ||
      url.password ||
      url.hash ||
      url.search
    ) {
      throw new Error(
        'LIVEKIT_URL must be a WebSocket URL without credentials, query, or fragment',
      );
    }
  }
  if (env.LIVEKIT_LOCAL_URL) {
    const url = new URL(env.LIVEKIT_LOCAL_URL);
    if (
      !['ws:', 'wss:'].includes(url.protocol) ||
      !['localhost', '127.0.0.1'].includes(url.hostname) ||
      url.username ||
      url.password ||
      url.hash ||
      url.search
    ) {
      throw new Error('LIVEKIT_LOCAL_URL is only for loopback WebSocket endpoints');
    }
  }
  return {
    port: positiveInteger(env.PORT, 3004, 'PORT', 65535),
    databaseUrl: env.DATABASE_URL,
    jwtSecret: env.JWT_SECRET,
    jwtAlgorithm,
    jwtPublicKey,
    trustProxyHops,
    origins,
    autoMigrate: env.AUTO_MIGRATE === 'true',
    tls: env.TLS_CERT_FILE
      ? { certFile: env.TLS_CERT_FILE, keyFile: env.TLS_KEY_FILE, serverName: env.TLS_SERVER_NAME }
      : null,
    poolMax: positiveInteger(env.DB_POOL_MAX, 10, 'DB_POOL_MAX', 100),
    videoKey: env.VIDEO_SDK_APP_ID || env.LIVEKIT_API_KEY || '',
    videoSecret: env.VIDEO_SDK_APP_CERTIFICATE || env.LIVEKIT_API_SECRET || '',
    livekitUrl: env.LIVEKIT_URL || '',
    localLivekitUrl: env.LIVEKIT_LOCAL_URL || '',
    callTokenTtl: positiveInteger(env.CALL_TOKEN_TTL_SECONDS, 600, 'CALL_TOKEN_TTL_SECONDS', 600),
  };
}

module.exports = { loadConfig };
