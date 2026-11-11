"""Exercise 6 entry point: creates the database and runs the LangGraph workflow.

The workflow logic now lives in separate files so each piece is easy to read
and explain on its own:
  - config.py             shared paths, env vars, model name
  - database.py           Step 1: create/query the SQLite database
  - state.py              AgentState (the shared data passed between nodes)
  - entry_node.py         decides: database tool or RAG tool?
  - database_tool_node.py Step 3: LLM -> SQL -> SQLite -> natural language
  - rag_node.py           Challenge 1: RAG over the exercise 3 vector index
  - workflow.py           wires all the nodes into the LangGraph graph
"""
from __future__ import annotations

from uuid import uuid4

from config import DATABASE_PATH
from database import create_database, get_table_counts
from workflow import build_workflow, invoke_with_memory


def main() -> None:
    """Create the database and run the workflow interactively."""
    create_database()
    print(f"SQLite database created at: {DATABASE_PATH}")
    print("Rows per table:", get_table_counts())

    app = build_workflow()
    thread_id = str(uuid4())

    # Hardcoded demo questions kept for reference only; disabled while running interactively.
    # for question in (
    #     "What is the most urgent ticket?",
    #     "What is artificial intelligence?",
    # ):
    #     result = app.invoke({"question": question})
    #     print(f"\nQuestion: {question}")
    #     print(f"Response: {result['final_response']}")

    while True:
        question = input("\nAsk a question about tickets, employees, projects, clients, or certifications (or type 'exit'): ").strip()
        if not question:
            continue
        if question.lower() in {"exit", "quit", "q"}:
            print("Exiting interactive mode.")
            break

        result = invoke_with_memory(app, question, thread_id)
        print(f"\nQuestion: {question}")
        print(f"Response:\n{result['final_response']}")


if __name__ == "__main__":
    main()
