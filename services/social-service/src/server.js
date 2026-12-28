require('dotenv').config({ quiet: true });
const { loadConfig } = require('./config');
const { createPool } = require('./db');
const { createApplication } = require('./app');
const { migrate } = require('../scripts/migrate');

async function main() {
  const config = loadConfig();
  const pool = createPool(config);
  try {
    if (config.autoMigrate) await migrate(pool);
    await pool.query('SELECT 1');
    const { server, io } = createApplication({ pool, config });
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.listen(config.port, '0.0.0.0', resolve);
    });
    console.log(
      `RecallMind social-service is listening over ${config.tls ? 'HTTPS' : 'HTTP'} on port ${config.port}`,
    );
    if (!config.videoKey || !config.videoSecret)
      console.log('Call tokens are disabled until LiveKit credentials are configured.');

    let stopping = false;
    const shutdown = async () => {
      if (stopping) return;
      stopping = true;
      const force = setTimeout(() => process.exit(1), 10000);
      force.unref();
      await new Promise((resolve) => io.close(resolve));
      server.closeIdleConnections();
      await pool.end();
      clearTimeout(force);
    };
    process.on('SIGTERM', shutdown);
    process.on('SIGINT', shutdown);
  } catch (error) {
    await pool.end();
    throw error;
  }
}

main().catch((error) => {
  console.error('Service could not start. Check configuration and database access.', {
    code: error.code || 'STARTUP',
  });
  process.exitCode = 1;
});
