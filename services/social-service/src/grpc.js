const path = require('node:path');
const grpc = require('@grpc/grpc-js');
const protoLoader = require('@grpc/proto-loader');

const root = path.resolve(__dirname, '../../../');
const options = {
  longs: Number,
  enums: String,
  defaults: true,
  includeDirs: [path.join(root, 'rpc'), path.join(root, 'services/progress-service/proto')],
};

async function startGrpc(repository) {
  const contracts = grpc.loadPackageDefinition(
    protoLoader.loadSync(path.join(root, 'rpc/recallmind.proto'), options),
  ).recallmind;
  const health = grpc.loadPackageDefinition(
    protoLoader.loadSync(path.join(root, 'rpc/health.proto'), options),
  ).grpc.health.v1;
  const accounts = new contracts.AccountsService(
    process.env.ACCOUNTS_GRPC_TARGET || 'localhost:50052',
    grpc.credentials.createInsecure(),
  );
  const server = new grpc.Server();
  server.addService(contracts.SocialService.service, {
    async getConnections(call, callback) {
      const values = call.metadata.get('authorization');
      if (values.length !== 1 || !/^Bearer \S+$/.test(String(values[0]))) {
        callback({ code: grpc.status.UNAUTHENTICATED, details: 'A bearer token is required' });
        return;
      }
      const metadata = new grpc.Metadata();
      metadata.set('authorization', values[0]);
      const deadline = Math.min(
        Number(call.getDeadline()),
        Date.now() + Number(process.env.GRPC_TIMEOUT_SECONDS || 5) * 1000,
      );
      try {
        const user = await new Promise((resolve, reject) => {
          accounts.getCurrentUser({}, metadata, { deadline }, (error, value) =>
            error ? reject(error) : resolve(value),
          );
        });
        const result = await repository.connections(user.id);
        callback(null, result);
      } catch (error) {
        callback({
          code: Number.isInteger(error.code) ? error.code : grpc.status.INTERNAL,
          details: Number.isInteger(error.code) ? error.details : 'Could not load connections',
        });
      }
    },
  });
  server.addService(health.Health.service, {
    check(call, callback) {
      if (call.request.service && call.request.service !== 'recallmind.SocialService') {
        callback({ code: grpc.status.NOT_FOUND, details: 'Unknown service' });
      } else {
        callback(null, { status: 'SERVING' });
      }
    },
  });
  const address = process.env.GRPC_BIND_ADDRESS || '0.0.0.0:50054';
  try {
    await new Promise((resolve, reject) => {
      server.bindAsync(address, grpc.ServerCredentials.createInsecure(), (error) =>
        error ? reject(error) : resolve(),
      );
    });
  } catch (error) {
    accounts.close();
    throw error;
  }
  console.log(`Social gRPC listening on ${address}`);
  return async () => {
    await new Promise((resolve) => {
      const timer = setTimeout(() => server.forceShutdown(), 5000);
      timer.unref();
      server.tryShutdown(() => {
        clearTimeout(timer);
        resolve();
      });
    });
    accounts.close();
  };
}

module.exports = { startGrpc };
