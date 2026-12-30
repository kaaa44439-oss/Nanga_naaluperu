import grpc
from jose import JWTError, jwt

from app.database import SessionLocal
from app.jwt_keys import PUBLIC_KEY
from app.models.user import User
from rpc import recallmind_pb2, recallmind_pb2_grpc
from rpc.runtime import RpcFailure, authorization, rpc_method, start_server


class AccountsService(recallmind_pb2_grpc.AccountsServiceServicer):
    @rpc_method
    def GetCurrentUser(self, request, context):
        token = authorization(context)[7:]
        try:
            claims = jwt.decode(token, PUBLIC_KEY, algorithms=["RS256"], options={"require_exp": True})
            user_id = int(claims["sub"])
            if user_id <= 0:
                raise ValueError("Invalid subject")
        except (JWTError, KeyError, ValueError, TypeError):
            raise RpcFailure(grpc.StatusCode.UNAUTHENTICATED, "Invalid or expired token")
        with SessionLocal() as db:
            user = db.get(User, user_id)
            if user is None:
                raise RpcFailure(grpc.StatusCode.UNAUTHENTICATED, "Account no longer exists")
            return recallmind_pb2.User(id=user.id, name=user.name, email=user.email)


def start_grpc():
    return start_server(
        lambda server: recallmind_pb2_grpc.add_AccountsServiceServicer_to_server(AccountsService(), server),
        ["recallmind.AccountsService"], 50052,
    )
