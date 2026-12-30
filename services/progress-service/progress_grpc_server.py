import grpc

from rpc import clients, progress_pb2, progress_pb2_grpc
from database import SessionLocal
from streak_service import complete_daily_quiz
import models
from rpc.runtime import RpcFailure, authorization, rpc_method, start_server


def authenticated_user_id(request, context):
    user = clients.current_user(authorization(context), context)
    user_id = str(user.id)
    if request.user_id and request.user_id != user_id:
        raise RpcFailure(grpc.StatusCode.PERMISSION_DENIED, "Cannot access another user's progress")
    return user_id

class ProgressService(progress_pb2_grpc.ProgressServiceServicer):

    @rpc_method
    def CompleteDailyQuiz(self, request, context):

        user_id = authenticated_user_id(request, context)
        db = SessionLocal()

        try:
            if not request.quiz_id.strip() or len(request.quiz_id) > 200:
                raise ValueError("quiz_id must contain between 1 and 200 characters")
            result = complete_daily_quiz(
                db,
                user_id,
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

    @rpc_method
    def GetStudyStats(self, request, context):
        user_id = authenticated_user_id(request, context)
        with SessionLocal() as db:
            cards = db.query(models.Card).filter(models.Card.user_id == user_id)
            streak = db.query(models.UserStreak).filter_by(user_id=user_id).first()
            return progress_pb2.StudyStats(
                user_id=user_id,
                total_cards=cards.count(),
                reviewed_cards=cards.filter(models.Card.repetitions > 0).count(),
                total_reviews=db.query(models.Review).join(models.Card).filter(models.Card.user_id == user_id).count(),
                current_streak=streak.current_streak if streak else 0,
                longest_streak=streak.longest_streak if streak else 0,
                total_quizzes=db.query(models.DailyQuizCompletion).filter_by(user_id=user_id).count(),
            )


def start_grpc():
    return start_server(
        lambda server: progress_pb2_grpc.add_ProgressServiceServicer_to_server(ProgressService(), server),
        ["recallmind.ProgressService"], 50051,
    )
def serve():
    import os
    from database import Base, engine
    Base.metadata.create_all(bind=engine)
    os.environ["GRPC_ENABLED"] = "true"
    server = start_grpc()
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        server.stop(grace=5).wait()


if __name__ == "__main__":
    serve()
