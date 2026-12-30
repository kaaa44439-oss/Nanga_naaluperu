from google.protobuf.empty_pb2 import Empty

from rpc import clients, progress_pb2, recallmind_pb2, recallmind_pb2_grpc
from rpc.runtime import authorization, rpc_method, start_server


def complete_quiz(auth, quiz_id, timezone, context=None):
    if not quiz_id.strip():
        raise ValueError("quiz_id is required")
    user = clients.current_user(auth, context)
    return clients.progress_call(
        "CompleteDailyQuiz",
        progress_pb2.QuizCompletionRequest(user_id=str(user.id), quiz_id=quiz_id, timezone=timezone),
        auth, context,
    )


def study_overview(auth, context=None):
    user = clients.current_user(auth, context)
    progress = clients.progress_call(
        "GetStudyStats", progress_pb2.StudyStatsRequest(user_id=str(user.id)), auth, context
    )
    social = clients.connections(auth, context)
    return recallmind_pb2.StudyOverview(user=user, progress=progress, social=social)


class ContentService(recallmind_pb2_grpc.ContentServiceServicer):
    @rpc_method
    def CompleteQuiz(self, request, context):
        return complete_quiz(authorization(context), request.quiz_id, request.timezone, context)

    @rpc_method
    def GetStudyOverview(self, request: Empty, context):
        return study_overview(authorization(context), context)


def start_grpc():
    return start_server(
        lambda server: recallmind_pb2_grpc.add_ContentServiceServicer_to_server(ContentService(), server),
        ["recallmind.ContentService"], 50053,
    )
