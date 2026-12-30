const fs = require('node:fs');
const { generateKeyPairSync } = require('node:crypto');

const privatePath = '/run/accounts-private/private_key.pem';
const publicPath = '/run/accounts-public/public_key.pem';
const hasPrivate = fs.existsSync(privatePath);
const hasPublic = fs.existsSync(publicPath);

if (hasPrivate !== hasPublic) {
  throw new Error('One signing key is missing. Restore the matching key volumes before starting.');
}

if (!hasPrivate) {
  const { privateKey, publicKey } = generateKeyPairSync('rsa', {
    modulusLength: 2048,
    privateKeyEncoding: { type: 'pkcs8', format: 'pem' },
    publicKeyEncoding: { type: 'spki', format: 'pem' },
  });
  fs.writeFileSync(privatePath, privateKey, { mode: 0o600 });
  fs.writeFileSync(publicPath, publicKey, { mode: 0o644 });
}

fs.chmodSync(privatePath, 0o600);
fs.chmodSync(publicPath, 0o644);
console.log(hasPrivate ? 'Using existing local signing keys.' : 'Created local signing keys.');
