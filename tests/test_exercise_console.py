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


if __name__ == "__main__":
    unittest.main()