import sys
import tempfile
import time
import unittest
from pathlib import Path

from exercise_runner import ProcessRun, discover_exercises, public_functions


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.runs = []

    def tearDown(self):
        for run in self.runs:
            if run.active:
                run.cancel()
            self.wait_for(lambda: not run.active)
        self.temporary.cleanup()

    def wait_for(self, condition, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return
            time.sleep(0.02)
        self.fail("Timed out waiting for subprocess state")

    def start(self, code):
        run = ProcessRun([sys.executable, "-u", "-c", code], self.root)
        self.runs.append(run)
        return run

    def test_discovers_new_exercises_in_numeric_order(self):
        for name in ("exercise10", "exercise2", "exercise7", "other"):
            directory = self.root / name
            directory.mkdir()
            (directory / "main.py").write_text("print('demo')", encoding="utf-8")
        self.assertEqual([item.directory.name for item in discover_exercises(self.root)], ["exercise2", "exercise7", "exercise10"])

    def test_discovers_functions_without_importing_script(self):
        script = self.root / "sample.py"
        script.write_text("raise RuntimeError('do not import')\ndef answer_question(question): pass", encoding="utf-8")
        self.assertEqual(public_functions(script), {"answer_question"})

    def test_live_prompt_input_and_unicode(self):
        run = self.start("print('Ready', flush=True); value = input('Question: '); print('Answer:', value)")
        self.wait_for(lambda: "Question: " in run.output())
        self.assertTrue(run.active)
        run.send("caf\u00e9")
        self.wait_for(lambda: not run.active)
        self.assertIn("Answer: caf\u00e9", run.output())
        self.assertEqual(run.status, "Completed")
        self.assertEqual(run.returncode, 0)

    def test_failure_captures_stderr(self):
        run = self.start("raise RuntimeError('test failure')")
        self.wait_for(lambda: not run.active)
        self.assertIn("RuntimeError: test failure", run.output())
        self.assertEqual(run.status, "Failed")

    def test_results_are_separate_from_process_log(self):
        code = "import json; marker='@@GENAI_'+'RESULT@@'; print('starting'); print(marker + json.dumps({'question':'hello','answer':'world','elapsed':0.1})); print('finished')"
        run = self.start(code)
        self.wait_for(lambda: not run.active)
        self.assertEqual(run.results(), [{"question": "hello", "answer": "world", "elapsed": 0.1}])
        self.assertIn("starting", run.process_log())
        self.assertNotIn("@@GENAI_RESULT@@", run.process_log())

    def test_cancel_while_waiting_for_input(self):
        run = self.start("input('Waiting: ')")
        self.wait_for(lambda: "Waiting: " in run.output())
        run.cancel()
        self.wait_for(lambda: not run.active)
        self.assertEqual(run.status, "Cancelled")
        self.assertGreater(run.elapsed, 0)

    def test_output_buffer_is_bounded(self):
        run = self.start("print('x' * 300000)")
        self.wait_for(lambda: not run.active)
        self.assertLess(len(run.output()), 201000)
        self.assertIn("Earlier output omitted", run.output())

    def test_large_input_does_not_block_cancellation(self):
        run = self.start("import time; print('Busy', flush=True); time.sleep(60)")
        self.wait_for(lambda: "Busy" in run.output())
        started = time.monotonic()
        run.send("x" * 100000)
        self.assertLess(time.monotonic() - started, 1)
        run.cancel()
        self.wait_for(lambda: not run.active)
        self.assertEqual(run.status, "Cancelled")

    def test_long_input_is_not_written_to_log(self):
        run = self.start("import sys; value=input(); print(len(value))")
        run.send("private text " * 100)
        self.wait_for(lambda: not run.active)
        self.assertIn("1,300 characters submitted", run.output())
        self.assertNotIn("private text", run.output())


if __name__ == "__main__":
    unittest.main()