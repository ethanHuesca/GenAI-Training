from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4


def load_exercise(script: Path):
    sys.path.insert(0, str(script.parent))
    spec = importlib.util.spec_from_file_location("console_exercise", script)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load exercise: {script}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("script", type=Path)
    parser.add_argument("function", choices=["answer_question", "answer_question_with_context", "generate_summary", "generate_summary_json", "classify_document", "exercise6_question"])
    args = parser.parse_args()
    print(f"Loading {args.script.name} | {args.function}", flush=True)
    module = load_exercise(args.script.resolve())
    exercise6_app = None
    exercise6_thread_id = str(uuid4())
    if args.function == "exercise6_question":
        module.create_database()
        exercise6_app = module.build_workflow()
        print("Database and workflow ready.", flush=True)
    print("READY | Enter a question or text. Type exit to finish.", flush=True)
    while True:
        try:
            question = input("\nQuestion> ")
        except EOFError:
            break
        try:
            payload = json.loads(question)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict) and isinstance(payload.get("question"), str):
            question = payload["question"]
        if question.strip().lower() in {"exit", "quit", "q"}:
            break
        if not question.strip():
            continue
        started = time.monotonic()
        print(f"\nExecuting {args.function}...", flush=True)
        try:
            if args.function == "exercise6_question":
                result = module.invoke_with_memory(exercise6_app, question, exercise6_thread_id)["final_response"]
            elif args.function == "classify_document":
                api_key = os.getenv("GROQ_API_KEY")
                if not api_key:
                    raise EnvironmentError("Missing GROQ_API_KEY environment variable.")
                result = module.classify_document(module.Groq(api_key=api_key), "console_input.txt", question)
            else:
                function = getattr(module, args.function)
                result = function(question)
        except Exception as error:
            print(f"ERROR | {type(error).__name__}: {error}", flush=True)
            print(f"Question failed in {time.monotonic() - started:.2f}s", flush=True)
            continue
        record = {
            "question": question,
            "answer": result,
            "elapsed": round(time.monotonic() - started, 2),
            "timestamp": datetime.now().astimezone().isoformat(timespec="minutes"),
        }
        print("@@GENAI_RESULT@@" + json.dumps(record, ensure_ascii=False, default=str), flush=True)
        print(f"Question completed in {record['elapsed']:.2f}s", flush=True)


if __name__ == "__main__":
    main()