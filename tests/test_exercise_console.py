import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from exercise_runner import Exercise, discover_exercises


ROOT = Path(__file__).resolve().parents[1]


def write_exercise7_api_fixture(directory):
    (directory / "api.py").write_text(
        "import json\n"
        "from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer\n"
        "class Handler(BaseHTTPRequestHandler):\n"
        "    def do_POST(self):\n"
        "        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))\n"
        "        if self.path == '/chat':\n"
        "            result = {'status': 'interrupted', 'interrupt': {'type': 'approve_sql', 'sql': 'SELECT 1', 'allowed_decisions': ['approve', 'edit', 'reject', 'redirect']}}\n"
        "        elif body['decision'] == 'approve':\n"
        "            result = {'status': 'interrupted', 'interrupt': {'type': 'review_answer', 'draft_answer': 'Mock accepted answer', 'allowed_decisions': ['accept', 'revise']}}\n"
        "        else:\n"
        "            result = {'status': 'completed', 'final_response': 'Approved answer'}\n"
        "        result['thread_id'] = body['thread_id']\n"
        "        data = json.dumps(result).encode()\n"
        "        self.send_response(200)\n"
        "        self.send_header('Content-Length', str(len(data)))\n"
        "        self.end_headers()\n"
        "        self.wfile.write(data)\n"
        "def create_server(port=0):\n"
        "    return ThreadingHTTPServer(('127.0.0.1', port), Handler)\n",
        encoding="utf-8",
    )


class ConsoleTests(unittest.TestCase):
    def test_worker_preserves_multiline_and_repeated_questions(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "demo.py"
            script.write_text("def answer_question(question):\n    return {'answer': question}\n", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-u", str(ROOT / "exercise_console_worker.py"), str(script), "answer_question"],
                input=json.dumps({"question": "first\nsecond"}) + "\nthird\nexit\n",
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("first\\nsecond", result.stdout)
            self.assertIn("third", result.stdout)
            self.assertEqual(result.stdout.count("Question completed in"), 2)
            self.assertIn("@@GENAI_RESULT@@", result.stdout)

    def test_worker_keeps_running_after_question_error(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "demo.py"
            script.write_text(
                "def answer_question(question):\n    if question == 'fail': raise ValueError('sample failure')\n    return question.upper()\n",
                encoding="utf-8",
            )
            result = subprocess.run(
                [sys.executable, "-u", str(ROOT / "exercise_console_worker.py"), str(script), "answer_question"],
                input="fail\nrecover\nexit\n",
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("ERROR | ValueError: sample failure", result.stdout)
            self.assertIn('"answer": "RECOVER"', result.stdout)

    def test_gui_displays_discovered_exercises(self):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=20)
        self.assertFalse(app.exception)
        self.assertEqual(len(app.radio[0].options), len(discover_exercises(ROOT)))
        self.assertTrue(any("STATUS" in item.value and "Ready" in item.value for item in app.caption))
        self.assertFalse(any("ELAPSED" in item.value for item in app.caption))
        self.assertTrue(next(button for button in app.button if button.label == "Stop session").disabled)
        widgets = [*app.selectbox, *app.text_input, *app.metric]
        self.assertFalse(any(getattr(item, "label", "") in {"Execution mode", "Arguments", "Exit code"} for item in widgets))

    def test_exercise4_guidance_lists_supported_topics(self):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=20)
        exercise = next(item for item in discover_exercises(ROOT) if item.directory.name == "exercise4")
        app.radio[0].set_value(exercise).run(timeout=20)
        self.assertFalse(app.exception)
        overview = " ".join(item.value for item in app.caption)
        for topic in ("Cleaning", "Metal Music", "Pets", "Transformers", "World Cup"):
            self.assertIn(topic, overview)
        self.assertIn("what can you do", overview)

    def test_overviews_are_trimmed_and_input_examples_remain(self):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=20)
        exercises = discover_exercises(ROOT)
        expected_placeholders = {
            "exercise1": "Try pasting:",
            "exercise2": "Try:",
            "exercise3": "Ask:",
            "exercise4": "Ask:",
            "exercise5": "Ask:",
            "exercise6": "Ask:",
            "exercise7": "Ask:",
        }
        removed_phrases = (
            "I don't know",
            "Build the index first",
            "closest allowed category",
            "Results are JSON",
            "Database changes are not allowed",
        )
        for exercise in exercises:
            with self.subTest(exercise=exercise.directory.name):
                app.radio[0].set_value(exercise).run(timeout=20)
                overview = " ".join(item.value for item in app.caption)
                self.assertTrue(any(phrase in overview for phrase in ("Summarize", "Paste", "Answer", "Use tools", "Route questions")))
                for phrase in removed_phrases:
                    self.assertNotIn(phrase, overview)
                question_input = next(item for item in app.text_input if item.label == "Question or text")
                self.assertIn(expected_placeholders[exercise.directory.name], question_input.placeholder)

    def test_gui_can_run_send_and_cancel(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "demo_activity.py"
            script.write_text("def answer_question(question):\n    return {'answer': question.upper()}\n", encoding="utf-8")
            exercise = Exercise(Path(directory), (script,))
            with patch("exercise_runner.discover_exercises", return_value=[exercise]):
                app = AppTest.from_file(str(ROOT / "streamlit_app.py"))
                with patch.object(Path, "relative_to", return_value=Path("fixture/demo_activity.py")):
                    app.run(timeout=20)
                    self.assertFalse(app.exception)
                    try:
                        question_input = next(item for item in app.text_input if item.label == "Question or text")
                        question_input.set_value("hello from the gui")
                        next(button for button in app.button if button.label == "Send").click().run()
                        deadline = time.monotonic() + 10
                        while time.monotonic() < deadline:
                            app.run()
                            messages = app.session_state["chat_messages_by_script"].get(str(script.resolve()), [])
                            if any(item["role"] == "assistant" and "HELLO FROM THE GUI" in json.dumps(item["content"]).upper() for item in messages):
                                break
                            time.sleep(0.02)
                        else:
                            run = app.session_state.get("process_run")
                            self.fail(f"The GUI did not show the worker response; run output: {run.output() if run else None}")
                        self.assertFalse(app.exception)
                        question_input = next(item for item in app.text_input if item.label == "Question or text")
                        self.assertEqual(question_input.value, "")
                        self.assertEqual([item["role"] for item in messages], ["user", "assistant"])
                        self.assertEqual(messages[0]["content"], "hello from the gui")
                        self.assertTrue(all(item["timestamp"] for item in messages))
                        self.assertTrue(any("chat-row user" in item.value for item in app.markdown))
                        self.assertTrue(any("chat-row assistant" in item.value for item in app.markdown))
                        question_input.set_value("second question")
                        next(button for button in app.button if button.label == "Send").click().run()
                        deadline = time.monotonic() + 10
                        while time.monotonic() < deadline:
                            app.run()
                            messages = app.session_state["chat_messages_by_script"].get(str(script.resolve()), [])
                            if any(item["role"] == "assistant" and "SECOND QUESTION" in json.dumps(item["content"]).upper() for item in messages):
                                break
                            time.sleep(0.02)
                        else:
                            self.fail("The active question session did not accept a follow-up")
                        question_input = next(item for item in app.text_input if item.label == "Question or text")
                        self.assertEqual(question_input.value, "")
                        self.assertEqual([item["role"] for item in messages], ["user", "assistant", "user", "assistant"])
                        next(button for button in app.button if button.label == "Stop session").click().run()
                        run = app.session_state["process_run"]
                        deadline = time.monotonic() + 10
                        while run.active and time.monotonic() < deadline:
                            time.sleep(0.02)
                        app.run()
                        self.assertEqual(run.status, "Cancelled")
                        self.assertFalse(app.exception)
                    finally:
                        run = app.session_state["process_run"]
                        if run.active:
                            run.cancel()

    def test_gui_prevents_sending_to_previous_exercise_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exercises = []
            for name in ("exercise1", "exercise2"):
                folder = root / name
                folder.mkdir()
                script = folder / f"{name}_activity.py"
                script.write_text("def answer_question(question):\n    return question.upper()\n", encoding="utf-8")
                exercises.append(Exercise(folder, (script,)))

            with patch("exercise_runner.discover_exercises", return_value=exercises):
                app = AppTest.from_file(str(ROOT / "streamlit_app.py"))
                with patch.object(Path, "relative_to", return_value=Path("fixture/activity.py")):
                    app.run(timeout=20)
                    try:
                        question_input = next(item for item in app.text_input if item.label == "Question or text")
                        question_input.set_value("first exercise")
                        next(button for button in app.button if button.label == "Send").click().run()
                        run = app.session_state["process_run"]
                        self.assertTrue(run.active)

                        app.radio[0].set_value(exercises[1]).run()
                        question_input = next(item for item in app.text_input if item.label == "Question or text")
                        question_input.set_value("second exercise")
                        next(button for button in app.button if button.label == "Send").click().run()

                        self.assertTrue(run.active)
                        self.assertTrue(any("active session belongs to Exercise1" in item.value for item in app.error))
                        self.assertEqual(app.session_state["run_label"], "Exercise1")
                    finally:
                        run = app.session_state.get("process_run")
                        if run and run.active:
                            run.cancel()

    def test_readme_view_and_back_preserve_chat_session(self):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=20)
        exercise = next(item for item in discover_exercises(ROOT) if item.directory.name == "exercise5")
        app.radio[0].set_value(exercise).run(timeout=20)
        app.session_state["chat_messages_by_script"] = {
            str(exercise.scripts[0].resolve()): [
                {"role": "user", "content": "A test question", "timestamp": "11/09/2026 01:00 PM"},
                {"role": "assistant", "content": "A test answer", "timestamp": "11/09/2026 01:01 PM"},
            ]
        }
        app.run(timeout=20)
        next(button for button in app.button if button.label == "Readme.md").click().run(timeout=20)
        self.assertFalse(app.exception)
        self.assertTrue(any("Tool Calling" in item.value for item in app.markdown))
        next(button for button in app.button if button.label == "Back to conversation").click().run(timeout=20)
        self.assertFalse(app.exception)
        self.assertTrue(any("chat-row user" in item.value for item in app.markdown))
        self.assertTrue(any("chat-row assistant" in item.value for item in app.markdown))

    def test_worker_resumes_exercise7_interruption(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "seventh_activity.py"
            script.write_text("", encoding="utf-8")
            write_exercise7_api_fixture(Path(directory))
            commands = (
                json.dumps({"question": "Show a record"})
                + "\n"
                + json.dumps({"action": "resume", "decision": {"decision": "approve"}})
                + "\n"
                + json.dumps({"action": "resume", "decision": {"decision": "accept"}})
                + "\nexit\n"
            )
            result = subprocess.run(
                [sys.executable, "-u", str(ROOT / "exercise_console_worker.py"), str(script), "exercise7_question"],
                input=commands,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('"status": "interrupted"', result.stdout)
            self.assertIn('"type": "review_answer"', result.stdout)
            self.assertIn('"status": "completed"', result.stdout)
            self.assertIn('"final_response": "Approved answer"', result.stdout)

    def test_worker_new_conversation_changes_thread_id(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory) / "seventh_activity.py"
            script.write_text("", encoding="utf-8")
            write_exercise7_api_fixture(Path(directory))
            commands = "\n".join([
                json.dumps({"question": "First conversation"}),
                json.dumps({"action": "new_conversation"}),
                json.dumps({"question": "Second conversation"}),
                "exit",
                "",
            ])
            result = subprocess.run(
                [sys.executable, "-u", str(ROOT / "exercise_console_worker.py"), str(script), "exercise7_question"],
                input=commands, capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            records = [json.loads(line.removeprefix("@@GENAI_RESULT@@")) for line in result.stdout.splitlines() if line.startswith("@@GENAI_RESULT@@")]
            threads = [record["answer"]["thread_id"] for record in records if "thread_id" in record["answer"]]
            self.assertEqual(len(threads), 2)
            self.assertNotEqual(threads[0], threads[1])

    def test_exercise7_pending_review_shows_decisions_and_disables_composer(self):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=20)
        exercise = next(item for item in discover_exercises(ROOT) if item.directory.name == "exercise7")
        app.radio[0].set_value(exercise).run(timeout=20)
        script_key = str(exercise.scripts[0].resolve())
        app.session_state["pending_exercise7_reviews"] = {
            script_key: {
                "type": "approve_sql",
                "question": "Show a record",
                "sql": "SELECT ticket_id FROM TICKETS",
                "allowed_decisions": ["approve", "edit", "reject", "redirect"],
            }
        }
        app.session_state["exercise7_review_ids"] = {script_key: "test-review"}
        app.run(timeout=20)
        self.assertFalse(app.exception)
        labels = [button.label for button in app.button]
        for label in ("Approve", "Edit & run", "Reject", "Redirect"):
            self.assertIn(label, labels)
        composer = next(item for item in app.text_input if item.label == "Question or text")
        self.assertTrue(composer.disabled)
        send_button = next(button for button in app.button if button.label == "Send")
        self.assertTrue(send_button.disabled)

    def test_exercise7_new_conversation_clears_previous_chat(self):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=20)
        exercise = next(item for item in discover_exercises(ROOT) if item.directory.name == "exercise7")
        app.radio[0].set_value(exercise).run(timeout=20)
        script_key = str(exercise.scripts[0].resolve())
        app.session_state["chat_messages_by_script"] = {
            script_key: [{"role": "user", "content": "Previous question", "timestamp": "Today"}]
        }
        app.session_state["pending_exercise7_reviews"] = {
            script_key: {"type": "approve_sql", "sql": "SELECT 1"}
        }
        app.run(timeout=20)
        next(button for button in app.button if button.label == "New conversation").click().run(timeout=20)
        self.assertEqual(app.session_state["chat_messages_by_script"][script_key], [])
        self.assertNotIn(script_key, app.session_state["pending_exercise7_reviews"])

    def test_exercise7_sql_approval_resumes_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exercise_dir = root / "exercise7"
            exercise_dir.mkdir()
            script = exercise_dir / "seventh_activity.py"
            script.write_text("", encoding="utf-8")
            write_exercise7_api_fixture(exercise_dir)
            exercise = Exercise(exercise_dir, (script,))
            with patch("exercise_runner.discover_exercises", return_value=[exercise]):
                app = AppTest.from_file(str(ROOT / "streamlit_app.py"))
                with patch.object(Path, "relative_to", return_value=Path("fixture/seventh_activity.py")):
                    app.run(timeout=20)
                    try:
                        question_input = next(item for item in app.text_input if item.label == "Question or text")
                        question_input.set_value("Question with human review")
                        next(button for button in app.button if button.label == "Send").click().run(timeout=20)
                        deadline = time.monotonic() + 10
                        while time.monotonic() < deadline:
                            app.run(timeout=20)
                            if any(button.label == "Approve" for button in app.button):
                                break
                            time.sleep(0.05)
                        self.assertTrue(any(button.label == "Approve" for button in app.button))
                        next(button for button in app.button if button.label == "Approve").click().run(timeout=20)
                        deadline = time.monotonic() + 10
                        while time.monotonic() < deadline:
                            app.run(timeout=20)
                            review = app.session_state["pending_exercise7_reviews"].get(str(script.resolve()))
                            if review and review.get("type") == "review_answer":
                                break
                            time.sleep(0.05)
                        review = app.session_state["pending_exercise7_reviews"].get(str(script.resolve()))
                        self.assertEqual(
                            review["type"],
                            "review_answer",
                            f"Pending review={review!r}; worker output={app.session_state['process_run'].output()}",
                        )
                        self.assertTrue(any(button.label == "Accept" for button in app.button))
                    finally:
                        run = app.session_state.get("process_run")
                        if run and run.active:
                            run.cancel()

    def test_exercise7_edit_does_not_ignore_redirect_instruction(self):
        with tempfile.TemporaryDirectory() as directory:
            exercise_dir = Path(directory) / "exercise7"
            exercise_dir.mkdir()
            script = exercise_dir / "seventh_activity.py"
            script.write_text("", encoding="utf-8")
            write_exercise7_api_fixture(exercise_dir)
            exercise = Exercise(exercise_dir, (script,))
            with patch("exercise_runner.discover_exercises", return_value=[exercise]):
                app = AppTest.from_file(str(ROOT / "streamlit_app.py")).run(timeout=20)
                try:
                    next(item for item in app.text_input if item.label == "Question or text").set_value("How many tickets does Jane Doe have?")
                    next(button for button in app.button if button.label == "Send").click().run(timeout=20)
                    deadline = time.monotonic() + 10
                    while time.monotonic() < deadline:
                        app.run(timeout=20)
                        if any(button.label == "Edit & run" for button in app.button):
                            break
                        time.sleep(0.05)
                    next(item for item in app.text_input if item.label == "New instruction").set_value("Look for John Doe tickets")
                    next(button for button in app.button if button.label == "Edit & run").click().run(timeout=20)
                    self.assertTrue(any("use Redirect" in error.value for error in app.error))
                    self.assertNotIn('"action": "resume"', app.session_state["process_run"].output())
                    self.assertTrue(any(button.label == "Redirect" for button in app.button))
                finally:
                    run = app.session_state.get("process_run")
                    if run and run.active:
                        run.cancel()


if __name__ == "__main__":
    unittest.main()