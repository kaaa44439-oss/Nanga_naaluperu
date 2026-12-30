"""Test the running local stack; creates two uniquely named development users."""
from contextlib import ExitStack
from pathlib import Path
import json
import os
import secrets
import sys
import unittest
from urllib.request import Request, urlopen
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import grpc
from google.protobuf.empty_pb2 import Empty
from grpc_health.v1 import health_pb2, health_pb2_grpc
from rpc import progress_pb2, progress_pb2_grpc, recallmind_pb2, recallmind_pb2_grpc


IN_DOCKER = Path('/.dockerenv').exists()
HTTP_TARGETS = {
    'Accounts': 'http://accounts-service:8000' if IN_DOCKER else f"http://localhost:{os.getenv('ACCOUNTS_PORT', '4001')}",
    'Content': 'http://content-service:4002' if IN_DOCKER else f"http://localhost:{os.getenv('CONTENT_PORT', '4002')}",
    'Progress': 'http://progress-api:8000' if IN_DOCKER else f"http://localhost:{os.getenv('PROGRESS_PORT', '4003')}",
    'Social': 'http://social-service:3004' if IN_DOCKER else f"http://localhost:{os.getenv('SOCIAL_PORT', '4004')}",
}
GRPC_TARGETS = {
    name: os.getenv(f'{name.upper()}_GRPC_TARGET',
                    f'{host}:{port}' if IN_DOCKER else f"localhost:{os.getenv(f'{name.upper()}_GRPC_PORT', str(port))}")
    for name, host, port in [('Progress', 'progress-api', 50051), ('Accounts', 'accounts-service', 50052),
                             ('Content', 'content-service', 50053), ('Social', 'social-service', 50054)]
}


def http(service, path, data=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"{HTTP_TARGETS[service]}{path}",
                      data=json.dumps(data).encode() if data is not None else None,
                      headers=headers)
    with urlopen(request, timeout=10) as response:
        return json.load(response)


class ConnectedServicesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stack = ExitStack()
        cls.addClassCleanup(cls.stack.close)
        cls.channels = {
            name: cls.stack.enter_context(grpc.insecure_channel(target))
            for name, target in GRPC_TARGETS.items()
        }
        cls.accounts = recallmind_pb2_grpc.AccountsServiceStub(cls.channels["Accounts"])
        cls.content = recallmind_pb2_grpc.ContentServiceStub(cls.channels["Content"])
        cls.social = recallmind_pb2_grpc.SocialServiceStub(cls.channels["Social"])
        cls.progress = progress_pb2_grpc.ProgressServiceStub(cls.channels["Progress"])
        cls.users, cls.tokens = [], []
        for index in range(2):
            email, password = f"grpc-{uuid4().hex}@example.com", secrets.token_urlsafe(18)
            cls.users.append(http('Accounts', "/auth/registration", {
                "name": f"gRPC smoke user {index}", "email": email, "password": password,
            }))
            cls.tokens.append(http('Accounts', "/auth/login", {"email": email, "password": password})["access_token"])

    def metadata(self, index=0):
        return (("authorization", f"Bearer {self.tokens[index]}"),)

    def test_01_http_and_grpc_health(self):
        for name in HTTP_TARGETS:
            self.assertEqual(http(name, "/health")["status"], "ok")
        for name, channel in self.channels.items():
            result = health_pb2_grpc.HealthStub(channel).Check(
                health_pb2.HealthCheckRequest(service=f"recallmind.{name}Service"), timeout=5)
            self.assertEqual(result.status, health_pb2.HealthCheckResponse.SERVING)

    def test_02_accounts_authentication(self):
        user = self.accounts.GetCurrentUser(Empty(), metadata=self.metadata(), timeout=5)
        self.assertEqual(user.id, self.users[0]["id"])
        self.assertEqual(user.email, self.users[0]["email"])

    def test_03_quiz_completion_and_duplicates(self):
        request = recallmind_pb2.CompleteQuizRequest(quiz_id=f"smoke-{uuid4().hex}", timezone="Asia/Kolkata")
        result = self.content.CompleteQuiz(request, metadata=self.metadata(), timeout=10)
        self.assertTrue(result.success, result.message)
        self.assertEqual(result.current_streak, 1)
        duplicate = self.content.CompleteQuiz(request, metadata=self.metadata(), timeout=10)
        self.assertFalse(duplicate.success)
        invalid = self.content.CompleteQuiz(
            recallmind_pb2.CompleteQuizRequest(quiz_id="invalid-zone", timezone="Invalid/Timezone"),
            metadata=self.metadata(), timeout=10)
        self.assertFalse(invalid.success)
        self.assertEqual(invalid.message, "Invalid timezone")
        stats = self.progress.GetStudyStats(
            progress_pb2.StudyStatsRequest(user_id=str(self.users[0]["id"])), metadata=self.metadata(), timeout=5)
        self.assertEqual(stats.total_quizzes, 1)
        self.assertEqual(stats.longest_streak, 1)

    def test_04_social_and_all_service_overview(self):
        http('Social', "/friends/request", {"addresseeId": self.users[1]["id"]}, self.tokens[0])
        incoming = http('Social', "/friends/requests", token=self.tokens[1])
        http('Social', "/friends/accept", {"friendshipId": incoming[0]["id"]}, self.tokens[1])
        group = http('Social', "/groups", {"name": "gRPC integration smoke"}, self.tokens[0])
        http('Social', f"/groups/{group['id']}/join", {}, self.tokens[1])
        overview = self.content.GetStudyOverview(Empty(), metadata=self.metadata(), timeout=10)
        self.assertEqual(overview.user.id, self.users[0]["id"])
        self.assertEqual(overview.progress.total_quizzes, 1)
        self.assertIn(self.users[1]["id"], overview.social.friend_ids)
        self.assertIn(self.users[1]["id"], overview.social.connected_user_ids)
        self.assertEqual(overview.social.groups[0].id, group["id"])

    def test_05_quiz_identity_isolation(self):
        overview = self.content.GetStudyOverview(Empty(), metadata=self.metadata(1), timeout=10)
        self.assertEqual(overview.user.id, self.users[1]["id"])
        self.assertEqual(overview.progress.total_quizzes, 0)
        self.assertEqual(overview.social.user_id, self.users[1]["id"])

    def test_06_http_to_grpc_routes(self):
        result = http('Content', "/quizzes/complete", {"quiz_id": f"http-{uuid4().hex}", "timezone": "UTC"}, self.tokens[1])
        self.assertTrue(result["success"])
        result = http('Content', "/study/overview", token=self.tokens[1])
        self.assertEqual(result["progress"]["total_quizzes"], 1)
        self.assertEqual(int(result["user"]["id"]), self.users[1]["id"])

    def test_07_reject_missing_and_forged_tokens(self):
        for call in (self.accounts.GetCurrentUser, self.content.GetStudyOverview, self.social.GetConnections):
            for metadata in ((), (("authorization", "Bearer forged.token.value"),)):
                with self.subTest(call=call, metadata=metadata):
                    with self.assertRaises(grpc.RpcError) as failure:
                        call(Empty(), metadata=metadata, timeout=10)
                    self.assertEqual(failure.exception.code(), grpc.StatusCode.UNAUTHENTICATED)

    def test_08_progress_identity_and_authentication(self):
        for metadata in ((), (("authorization", "Bearer forged.token.value"),)):
            for method, request in (
                (self.progress.GetStudyStats, progress_pb2.StudyStatsRequest()),
                (self.progress.CompleteDailyQuiz, progress_pb2.QuizCompletionRequest(quiz_id='unauthorized', timezone='UTC')),
            ):
                with self.subTest(method=method, metadata=metadata):
                    with self.assertRaises(grpc.RpcError) as failure:
                        method(request, metadata=metadata, timeout=10)
                    self.assertEqual(failure.exception.code(), grpc.StatusCode.UNAUTHENTICATED)
        for method, request in (
            (self.progress.GetStudyStats, progress_pb2.StudyStatsRequest(user_id=str(self.users[1]['id']))),
            (self.progress.CompleteDailyQuiz, progress_pb2.QuizCompletionRequest(
                user_id=str(self.users[1]['id']), quiz_id='impersonation', timezone='UTC')),
        ):
            with self.subTest(method=method):
                with self.assertRaises(grpc.RpcError) as failure:
                    method(request, metadata=self.metadata(), timeout=10)
                self.assertEqual(failure.exception.code(), grpc.StatusCode.PERMISSION_DENIED)
        stats = self.progress.GetStudyStats(progress_pb2.StudyStatsRequest(), metadata=self.metadata(1), timeout=10)
        self.assertEqual(stats.total_quizzes, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
