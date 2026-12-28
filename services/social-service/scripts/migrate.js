const fs = require('node:fs/promises');
const path = require('node:path');

async function migrate(pool) {
  const directory = path.join(__dirname, '../sql');
  const files = (await fs.readdir(directory)).filter((file) => /^\d+.*\.sql$/.test(file)).sort();
  const statements = await Promise.all(
    files.map((file) => fs.readFile(path.join(directory, file), 'utf8')),
  );
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    for (const sql of statements) await client.query(sql);
    await client.query('COMMIT');
  } catch (error) {
    await client.query('ROLLBACK');
    throw error;
  } finally {
    client.release();
  }
}

if (require.main === module) {
  require('dotenv').config({ quiet: true });
  const { loadConfig } = require('../src/config');
  const { createPool } = require('../src/db');
  (async () => {
    const pool = createPool(loadConfig());
    try {
      await migrate(pool);
      console.log('Social tables are ready.');
    } finally {
      await pool.end();
    }
  })().catch((error) => {
    console.error('Migration failed. Check DATABASE_URL and database access.', {
      code: error.code || 'MIGRATION',
    });
    process.exitCode = 1;
  });
}

module.exports = { migrate };
