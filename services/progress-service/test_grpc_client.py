"""Manual client: set ACCESS_TOKEN to an accounts-service access token first."""
import os
from uuid import uuid4

import grpc

from proto import progress_pb2, progress_pb2_grpc


def main():
    token = os.getenv("ACCESS_TOKEN")
    if not token:
        raise SystemExit("Set ACCESS_TOKEN to an accounts-service access token first.")
    target = os.getenv("PROGRESS_GRPC_TARGET", "localhost:50051")
    with grpc.insecure_channel(target) as channel:
        stub = progress_pb2_grpc.ProgressServiceStub(channel)
        response = stub.CompleteDailyQuiz(
            progress_pb2.QuizCompletionRequest(quiz_id=f"manual-{uuid4().hex}", timezone="Asia/Kolkata"),
            metadata=(("authorization", f"Bearer {token}"),),
            timeout=10,
        )
    print("Success:", response.success)
    print("Current streak:", response.current_streak)
    print("Message:", response.message)


if __name__ == "__main__":
    main()
