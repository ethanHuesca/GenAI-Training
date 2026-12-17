from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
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
    parser.add_argument("function", choices=["answer_question", "answer_question_with_context", "generate_summary", "generate_summary_json", "classify_document", "exercise6_question", "exercise7_question"])
    args = parser.parse_args()
    print(f"Loading {args.script.name} | {args.function}", flush=True)
    module = load_exercise(args.script.resolve())
    exercise6_app = None
    exercise6_thread_id = str(uuid4())
    if args.function == "exercise6_question":
        module.create_database()
        exercise6_app = module.build_workflow()
        print("Database and workflow ready.", flush=True)
    exercise7_app = None
    exercise7_thread_id = str(uuid4())
    if args.function == "exercise7_question":
        from api import create_server

        exercise7_app = create_server(port=0)
        threading.Thread(target=exercise7_app.serve_forever, daemon=True).start()
        exercise7_api_url = f"http://127.0.0.1:{exercise7_app.server_address[1]}"
        print("Exercise 7 local API ready.", flush=True)

    def exercise7_request(path, body):
        request = Request(
            exercise7_api_url + path,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=180) as response:
                return json.load(response)
        except HTTPError as error:
            details = json.load(error)
            raise RuntimeError(details.get("error", "Exercise 7 API request failed")) from error
    print("READY | Enter a question or text. Type exit to finish.", flush=True)
    while True:
        try:
            input_line = input("\nQuestion> ")
        except EOFError:
            break
        try:
            payload = json.loads(input_line)
        except json.JSONDecodeError:
            payload = None
        resume_decision = None
        question = input_line
        if args.function == "exercise7_question" and isinstance(payload, dict):
            if payload.get("action") == "resume" and isinstance(payload.get("decision"), dict):
                resume_decision = payload["decision"]
                question = ""
            elif payload.get("action") == "new_conversation":
                exercise7_thread_id = str(uuid4())
                print("@@GENAI_RESULT@@" + json.dumps({"answer": {"status": "reset"}}), flush=True)
                continue
            elif isinstance(payload.get("question"), str):
                question = payload["question"]
        elif isinstance(payload, dict) and isinstance(payload.get("question"), str):
            question = payload["question"]
        if resume_decision is not None:
            started = time.monotonic()
            print("\nResuming Exercise 7 after human review...", flush=True)
            try:
                exercise7_response = exercise7_request("/resume", {
                    "thread_id": exercise7_thread_id,
                    "decision": resume_decision.get("decision"),
                    "payload": {key: value for key, value in resume_decision.items() if key != "decision"},
                })
                record = {
                    "question": "",
                    "answer": exercise7_response,
                    "elapsed": round(time.monotonic() - started, 2),
                    "timestamp": datetime.now().astimezone().isoformat(timespec="minutes"),
                }
                print("@@GENAI_RESULT@@" + json.dumps(record, ensure_ascii=False, default=str), flush=True)
            except Exception as error:
                print(f"ERROR | {type(error).__name__}: {error}", flush=True)
                print(f"Review decision failed in {time.monotonic() - started:.2f}s", flush=True)
                print("@@GENAI_RESULT@@" + json.dumps({"answer": {"status": "error", "error": str(error)}}), flush=True)
            continue
        if question.strip().lower() in {"exit", "quit", "q"}:
            break
        if not question.strip():
            continue
        started = time.monotonic()
        print(f"\nExecuting {args.function}...", flush=True)
        try:
            if args.function == "exercise6_question":
                result = module.invoke_with_memory(exercise6_app, question, exercise6_thread_id)["final_response"]
            elif args.function == "exercise7_question":
                exercise7_response = exercise7_request("/chat", {"thread_id": exercise7_thread_id, "message": question})
                result = exercise7_response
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
            if args.function == "exercise7_question":
                print("@@GENAI_RESULT@@" + json.dumps({"answer": {"status": "error", "error": str(error)}}), flush=True)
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