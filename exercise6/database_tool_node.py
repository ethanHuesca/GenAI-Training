"""Step 3 tool node: the LLM turns a question into SQL, runs it, and explains the result."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

from config import DATABASE_PATH
from database import get_database_schema
from llm import ask_llm
from state import AgentState

SQL_PROMPT = (
    "You convert questions into one SQLite SELECT statement. Return only the SQL, "
    "no markdown, no explanation. Never write data (no INSERT, UPDATE, DELETE, DROP, "
    "ALTER, CREATE, REPLACE, MERGE, TRUNCATE).\n\n"
    "Tables, columns, and the real values stored in short text columns:\n{schema}\n\n"
    "Guidelines:\n"
    "- Users speak naturally and use synonyms. Map their words to the real stored values "
    "above (for example, words meaning 'most important' or 'pressing' map to the highest "
    "priority value, words meaning 'minor' or 'not important' map to the lowest).\n"
    "- Priority is a ranked scale: Critical > High > Medium > Low. Rank it with "
    "CASE priority WHEN 'Critical' THEN 4 WHEN 'High' THEN 3 WHEN 'Medium' THEN 2 "
    "WHEN 'Low' THEN 1 END; never sort it alphabetically.\n"
    "- Never drop tied results. For 'highest', 'lowest', 'most', 'least', 'top', etc., "
    "do NOT use LIMIT 1; instead keep every row equal to the extreme value with a "
    "subquery, e.g. WHERE <rank> = (SELECT MAX(<rank>) FROM ...) or HAVING COUNT(*) = "
    "(SELECT MAX(cnt) FROM (...)). Only use LIMIT when the user asks for a specific number.\n"
    "- When the question asks 'who' or 'which' person/item, use SELECT DISTINCT to avoid "
    "repeating the same name, but include every distinct match.\n"
    "- Match names case-insensitively and ignore filler words the user adds "
    "(e.g. 'Project Phoenix' should match name 'Phoenix').\n"
    "- For 'this month', 'today', etc., use SQLite date functions relative to date('now').\n"
    "- Select the columns needed to fully answer the question."
)

ANSWER_PROMPT = (
    "You write the final answer for a user, using ONLY the database rows provided. "
    "Never invent data that is not in the rows. The rows are the result of the SQL shown, "
    "so any filter in that SQL (e.g. WHERE name = 'Phoenix') already applies to them.\n"
    "- Mirror the user's own wording (if they asked for the 'least urgent' tickets, "
    "say 'The least urgent tickets are...').\n"
    "- One row: answer in one or two natural sentences.\n"
    "- Several rows: always mention every one of them, even if the question was worded "
    "in the singular (e.g. 'who is assigned...' with two people -> name both). Use one "
    "short intro sentence, then one line per item starting with '- ', including the "
    "useful details of each item.\n"
    "- No rows: say politely that no matching records were found.\n"
    "- Plain text only, no tables or markdown headings."
)


def _clean_sql(raw_sql: str) -> str:
    """Remove code fences or trailing semicolons the model may add around the SQL."""
    sql = raw_sql.strip().strip("`").strip()
    if sql.lower().startswith("sql"):
        sql = sql[3:].strip()
    return sql.rstrip(";").strip()


def generate_sql_query(question: str) -> str:
    """Ask the LLM to translate a user question into one SQLite SELECT query."""
    return _clean_sql(ask_llm(SQL_PROMPT.format(schema=get_database_schema()), question))


def database_tool_node_llm(state: AgentState) -> AgentState:
    """Generate SQL with the LLM and execute it against SQLite (read-only)."""
    question = state.get("resolved_question", state["question"])
    sql_query = generate_sql_query(question)
    if not sql_query.lower().startswith("select"):
        raise ValueError("The generated query was rejected because it is not a SELECT statement.")

    with closing(sqlite3.connect(DATABASE_PATH, timeout=30)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(sql_query).fetchall()

    return {
        "sql_query": sql_query,
        "query_result": [dict(row) for row in rows],
    }


def format_response_node(state: AgentState) -> AgentState:
    """Ask the LLM to explain the returned rows in natural language, grounded in the data."""
    rows = state.get("query_result", [])
    sql_query = state.get("sql_query", "")
    user_message = (
        f"Question: {state.get('question', '')}\n\n"
        f"Interpreted question: {state.get('resolved_question', state.get('question', ''))}\n\n"
        f"SQL that produced the rows: {sql_query}\n\n"
        f"Database rows (JSON): {json.dumps(rows, default=str)}"
    )
    answer = ask_llm(ANSWER_PROMPT, user_message)

    # Keep the SQL diagnostic available as evidence, but do not expose it in the chat reply.
    # return {"final_response": f"SQL used: {sql_query}\n\n{answer}" if sql_query else answer}
    return {"final_response": answer}
