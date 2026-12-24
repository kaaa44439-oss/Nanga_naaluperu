import grpc
from concurrent import futures

from proto import progress_pb2, progress_pb2_grpc
from database import SessionLocal
from streak_service import complete_daily_quiz

class ProgressService(progress_pb2_grpc.ProgressServiceServicer):

    def CompleteDailyQuiz(self, request, context):

        db = SessionLocal()

        try:
            result = complete_daily_quiz(
                db,
                request.user_id,
                request.quiz_id,
                request.timezone
            )

            return progress_pb2.QuizCompletionResponse(
                success=True,
                current_streak=result["current_streak"],
                message=result["message"]
            )

        except ValueError as e:
            return progress_pb2.QuizCompletionResponse(
                success=False,
                current_streak=0,
                message=str(e)
            )

        except Exception:
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details("Internal server error")
            return progress_pb2.QuizCompletionResponse()

        finally:
            db.close()
def serve():

    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10)
    )

    progress_pb2_grpc.add_ProgressServiceServicer_to_server(
        ProgressService(),
        server
    )

    server.add_insecure_port("[::]:50051")

    server.start()

    print("Progress gRPC Server running on port 50051")

    server.wait_for_termination()


if __name__ == "__main__":
    serve()