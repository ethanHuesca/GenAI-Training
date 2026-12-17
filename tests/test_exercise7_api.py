import importlib.util
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
EXERCISE7 = ROOT / "exercise7"
REQUIRED_MODULES = ("dotenv", "langchain_core", "langgraph", "groq")
HAS_EXERCISE7_DEPENDENCIES = all(importlib.util.find_spec(name) for name in REQUIRED_MODULES)


@unittest.skipUnless(HAS_EXERCISE7_DEPENDENCIES, "Exercise 7 dependencies are not installed in this Python environment")
class Exercise7ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(EXERCISE7))
        import api

        cls.api = api

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(EXERCISE7))

    def setUp(self):
        self.graph = FakeGraph()
        self.server = self.api.create_server(self.graph, port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def request_json(self, method, path, body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = Request(self.base_url + path, data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            response = urlopen(request, timeout=3)
        except HTTPError as error:
            response = error
        return response.status, json.loads(response.read().decode("utf-8"))

    def test_chat_returns_sql_interrupt_payload(self):
        with patch.object(
            self.api,
            "invoke_with_memory",
            return_value={
                "status": "interrupted",
                "interrupt": {
                    "type": "approve_sql",
                    "sql": "SELECT 1",
                    "allowed_decisions": ["approve", "edit", "reject", "redirect"],
                },
            },
        ) as invoke:
            status, response = self.request_json(
                "POST",
                "/chat",
                {"thread_id": "api-thread-1", "message": "Show a record"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(response["status"], "interrupted")
        self.assertEqual(response["interrupt"]["type"], "approve_sql")
        self.assertEqual(invoke.call_args.args[2], "api-thread-1")

    def test_resume_uses_same_thread_and_returns_completed_answer(self):
        with patch.object(
            self.api,
            "resume_with_memory",
            return_value={"status": "completed", "final_response": "Approved answer"},
        ) as resume:
            status, response = self.request_json(
                "POST",
                "/resume",
                {
                    "thread_id": "api-thread-1",
                    "decision": "edit",
                    "payload": {"sql": "SELECT 1"},
                },
            )
        self.assertEqual(status, 200)
        self.assertEqual(response["status"], "completed")
        self.assertEqual(response["final_response"], "Approved answer")
        self.assertEqual(resume.call_args.args[1], "api-thread-1")
        self.assertEqual(resume.call_args.args[2], {"sql": "SELECT 1", "decision": "edit"})

    def test_state_returns_history_and_pending_interrupt(self):
        self.graph.snapshot = SimpleNamespace(
            values={"messages": [
                SimpleNamespace(type="human", content="Show a record"),
            ]},
            tasks=(SimpleNamespace(interrupts=(SimpleNamespace(value={"type": "approve_sql", "sql": "SELECT 1"}),)),),
        )
        status, response = self.request_json("GET", "/state/api-thread-1")
        self.assertEqual(status, 200)
        self.assertEqual(response["status"], "interrupted")
        self.assertEqual(response["history"], [{"role": "user", "content": "Show a record"}])
        self.assertEqual(response["pending_interrupt"]["type"], "approve_sql")

    def test_chat_rejects_empty_message(self):
        status, response = self.request_json(
            "POST",
            "/chat",
            {"thread_id": "api-thread-1", "message": "   "},
        )
        self.assertEqual(status, 400)
        self.assertIn("message", response["error"])

    def test_state_returns_completed_conversation_history(self):
        self.graph.snapshot = SimpleNamespace(
            values={"messages": [
                SimpleNamespace(type="human", content="Show a record"),
                SimpleNamespace(type="ai", content="One record was found."),
            ]},
            tasks=(),
        )
        status, response = self.request_json("GET", "/state/api-thread-2")
        self.assertEqual(status, 200)
        self.assertEqual(response["status"], "completed")
        self.assertIsNone(response["pending_interrupt"])
        self.assertEqual(
            response["history"],
            [
                {"role": "user", "content": "Show a record"},
                {"role": "assistant", "content": "One record was found."},
            ],
        )


class FakeGraph:
    def __init__(self):
        self.snapshot = SimpleNamespace(values={}, tasks=())

    def get_state(self, config):
        self.last_config = config
        return self.snapshot


if __name__ == "__main__":
    unittest.main()
