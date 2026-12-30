import logging
import os
from concurrent import futures
from functools import wraps

import grpc
from grpc_health.v1 import health, health_pb2, health_pb2_grpc


class RpcFailure(Exception):
    def __init__(self, code, details):
        super().__init__(details)
        self.code = code
        self.details = details


def rpc_method(method):
    @wraps(method)
    def call(self, request, context):
        try:
            return method(self, request, context)
        except RpcFailure as exc:
            context.abort(exc.code, exc.details)
        except grpc.RpcError as exc:
            context.abort(exc.code(), exc.details())
        except ValueError as exc:
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        except Exception:
            logging.exception("gRPC method %s failed", method.__name__)
            context.abort(grpc.StatusCode.INTERNAL, "Internal server error")

    return call


def authorization(context):
    values = [value for key, value in context.invocation_metadata() if key == "authorization"]
    if len(values) != 1 or not values[0].startswith("Bearer ") or not values[0][7:].strip():
        raise RpcFailure(grpc.StatusCode.UNAUTHENTICATED, "A bearer token is required")
    return values[0]


def timeout(context=None):
    seconds = float(os.getenv("GRPC_TIMEOUT_SECONDS", "5"))
    if context is not None and context.time_remaining() is not None:
        seconds = min(seconds, context.time_remaining())
    return max(0.001, seconds)


def start_server(register, service_names, default_port):
    """Start only when enabled, allowing each existing HTTP app to run independently."""
    if os.getenv("GRPC_ENABLED", "false").lower() != "true":
        return None
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    register(server)
    health_service = health.HealthServicer()
    health_pb2_grpc.add_HealthServicer_to_server(health_service, server)
    address = os.getenv("GRPC_BIND_ADDRESS", f"0.0.0.0:{default_port}")
    if not server.add_insecure_port(address):
        raise RuntimeError(f"Could not bind gRPC server to {address}")
    server.start()
    for name in ["", *service_names]:
        health_service.set(name, health_pb2.HealthCheckResponse.SERVING)
    logging.getLogger(__name__).warning("gRPC listening on %s", address)
    return server


def stop_server(server):
    if server is not None:
        server.stop(grace=5).wait()
