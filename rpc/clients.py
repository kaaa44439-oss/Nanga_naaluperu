import os

import grpc
from google.protobuf.empty_pb2 import Empty

from rpc import progress_pb2_grpc, recallmind_pb2_grpc
from rpc.runtime import timeout


def current_user(auth, context=None):
    with grpc.insecure_channel(os.getenv("ACCOUNTS_GRPC_TARGET", "localhost:50052")) as channel:
        return recallmind_pb2_grpc.AccountsServiceStub(channel).GetCurrentUser(
            Empty(), metadata=(("authorization", auth),), timeout=timeout(context)
        )


def progress_call(method, request, auth, context=None):
    with grpc.insecure_channel(os.getenv("PROGRESS_GRPC_TARGET", "localhost:50051")) as channel:
        return getattr(progress_pb2_grpc.ProgressServiceStub(channel), method)(
            request, metadata=(("authorization", auth),), timeout=timeout(context)
        )


def connections(auth, context=None):
    with grpc.insecure_channel(os.getenv("SOCIAL_GRPC_TARGET", "localhost:50054")) as channel:
        return recallmind_pb2_grpc.SocialServiceStub(channel).GetConnections(
            Empty(), metadata=(("authorization", auth),), timeout=timeout(context)
        )
