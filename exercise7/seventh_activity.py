"""Exercise 7 entry point: supervised Exercise 6/6.5 workflow with human review.

The copied workflow is organized into the same focused modules as Exercise 6,
plus additional interrupt and resume handling in workflow.py and
database_tool_node.py.
"""
from __future__ import annotations

from uuid import uuid4

from config import DATABASE_PATH
from database import create_database, get_table_counts
from workflow import build_workflow, invoke_with_memory, resume_with_memory


def main() -> None:
    """Create the Exercise 7 database and run an interrupt-aware terminal session."""
    create_database()
    print(f"SQLite database created at: {DATABASE_PATH}")
    print("Rows per table:", get_table_counts())

    app = build_workflow()
    thread_id = str(uuid4())

    while True:
        question = input("\nAsk a supervised workflow question (or type 'exit'): ").strip()
        if not question:
            continue
        if question.lower() in {"exit", "quit", "q"}:
            print("Exiting interactive mode.")
            break

        response = invoke_with_memory(app, question, thread_id)
        print(f"\nStatus: {response['status']}")
        if response["status"] == "interrupted":
            print("Pending interrupt:", response["interrupt"])
            print("Use the GUI or /resume API to continue this workflow.")
            continue
        print("Response:")
        print(response["final_response"])
