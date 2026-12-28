const fs = require('node:fs');
const tls = require('node:tls');
const net = require('node:net');
const secure = Boolean(process.env.TLS_CERT_FILE);
const transport = require(secure ? 'node:https' : 'node:http');
const options = {
  hostname: '127.0.0.1',
  port: process.env.PORT || 3004,
  path: '/ready',
  timeout: 3500,
};
if (secure) {
  const expectedName = process.env.TLS_SERVER_NAME;
  if (!expectedName) process.exit(1);
  options.servername = net.isIP(expectedName) ? undefined : expectedName;
  options.checkServerIdentity = (_, certificate) =>
    tls.checkServerIdentity(expectedName, certificate);
  if (process.env.TLS_CA_FILE) options.ca = fs.readFileSync(process.env.TLS_CA_FILE);
}
const request = transport.get(options, (response) => {
  response.resume();
  if (response.statusCode !== 200) process.exitCode = 1;
});
request.on('timeout', () => {
  request.destroy();
  process.exitCode = 1;
});
request.on('error', () => {
  process.exitCode = 1;
});
