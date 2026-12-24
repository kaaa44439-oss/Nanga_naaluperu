import grpc

from proto import progress_pb2, progress_pb2_grpc


channel = grpc.insecure_channel("localhost:50051")

stub = progress_pb2_grpc.ProgressServiceStub(channel)

request = progress_pb2.QuizCompletionRequest(
    user_id="grpc_test_user_001",
    quiz_id="grpc_test_quiz_001",
    timezone="Asia/Kolkata"
)

response = stub.CompleteDailyQuiz(request)

print("Success:", response.success)
print("Current streak:", response.current_streak)
print("Message:", response.message)

channel.close()