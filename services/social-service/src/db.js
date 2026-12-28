const { Pool } = require('pg');

function createPool(config) {
  // Leave TLS verification to pg and the connection URL; never disable certificates.
  const pool = new Pool({
    connectionString: config.databaseUrl,
    max: config.poolMax,
    connectionTimeoutMillis: 10000,
    idleTimeoutMillis: 30000,
    statement_timeout: 10000,
    application_name: 'recallmind-social-service',
  });
  pool.on('error', () => console.error('An idle PostgreSQL connection failed'));
  return pool;
}

module.exports = { createPool };
