import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class ModelDefaultsTests(unittest.TestCase):
    def test_all_exercises_use_the_same_groq_default(self):
        scripts = [
            "exercise1/first_activity.py",
            "exercise2/second_activity.py",
            "exercise3/third_activity.py",
            "exercise4/fourth_activity.py",
            "exercise5/fifth_activity.py",
            "exercise6/config.py",
        ]
        for script in scripts:
            with self.subTest(script=script):
                tree = ast.parse((ROOT / script).read_text(encoding="utf-8"))
                defaults = [
                    node.args[1].value
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "getenv"
                    and len(node.args) == 2
                    and isinstance(node.args[0], ast.Constant)
                    and node.args[0].value == "MODEL_NAME"
                    and isinstance(node.args[1], ast.Constant)
                ]
                self.assertEqual(defaults, ["openai/gpt-oss-20b"])
                retired_models = [
                    node.value for node in ast.walk(tree)
                    if isinstance(node, ast.Constant)
                    and isinstance(node.value, str)
                    and node.value.startswith("llama-3.")
                ]
                self.assertEqual(retired_models, [])


if __name__ == "__main__":
    unittest.main()