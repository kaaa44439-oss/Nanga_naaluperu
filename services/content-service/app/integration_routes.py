import grpc
from fastapi import APIRouter, Header, HTTPException
from google.protobuf.json_format import MessageToDict
from pydantic import BaseModel, Field

from app.grpc_service import complete_quiz, study_overview

router = APIRouter()


class QuizCompletion(BaseModel):
    quiz_id: str = Field(min_length=1, max_length=200)
    timezone: str = "UTC"


def call_rpc(operation):
    try:
        return MessageToDict(operation(), preserving_proto_field_name=True, always_print_fields_with_no_presence=True)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except grpc.RpcError as exc:
        status = {
            grpc.StatusCode.UNAUTHENTICATED: 401,
            grpc.StatusCode.PERMISSION_DENIED: 403,
            grpc.StatusCode.INVALID_ARGUMENT: 400,
            grpc.StatusCode.DEADLINE_EXCEEDED: 504,
            grpc.StatusCode.UNAVAILABLE: 503,
        }.get(exc.code(), 502)
        raise HTTPException(status, exc.details()) from exc


def require_auth(value):
    if not value or not value.startswith("Bearer "):
        raise HTTPException(401, "A bearer token is required")
    return value


@router.post("/quizzes/complete")
def quiz_complete(body: QuizCompletion, authorization: str | None = Header(default=None)):
    auth = require_auth(authorization)
    return call_rpc(lambda: complete_quiz(auth, body.quiz_id, body.timezone))


@router.get("/study/overview")
def overview(authorization: str | None = Header(default=None)):
    auth = require_auth(authorization)
    return call_rpc(lambda: study_overview(auth))
