"""Step 3 tool node: the LLM turns a question into SQL, runs it, and explains the result."""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing

from config import DATABASE_PATH
from database import get_database_schema
from llm import ask_llm
from state import AgentState
from langgraph.types import Command, interrupt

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
    "- Ticket status values are distinct: 'Open' means open; 'In Progress' is not open. "
    "For a request about open tickets, filter status = 'Open' only.\n"
    "- For 'which employee has the least open tickets', count tickets whose status is "
    "exactly 'Open', exclude employees with zero open tickets, and return every employee "
    "tied for the smallest positive count. Do not count 'In Progress' tickets.\n"
    "- A read-only query may use a WITH clause (CTE), but it must end in a SELECT query. "
    "Never use a CTE to perform writes.\n"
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


FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|CREATE|ALTER|MERGE|TRUNCATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)


def _clean_sql(raw_sql: str) -> str:
    """Remove code fences or trailing semicolons the model may add around the SQL."""
    sql = raw_sql.strip().strip("`").strip()
    if sql.lower().startswith("sql"):
        sql = sql[3:].strip()
    return sql.rstrip(";").strip()


def generate_sql_query(question: str) -> str:
    """Ask the LLM for SQL and correct a common open-ticket status ambiguity once."""
    system_prompt = SQL_PROMPT.format(schema=get_database_schema())
    sql_query = _clean_sql(ask_llm(system_prompt, question))

    asks_about_open_tickets = "open ticket" in question.lower()
    exact_open_status = re.search(r"\bstatus\s*=\s*['\"]open['\"]", sql_query, re.IGNORECASE)
    counts_in_progress = re.search(r"\bin\s*\([^)]*['\"]in progress['\"]", sql_query, re.IGNORECASE)
    if asks_about_open_tickets and (not exact_open_status or counts_in_progress):
        correction_prompt = (
            system_prompt
            + "\nCORRECTION: For this request, ticket status must be exactly 'Open'. "
            "Do not include 'In Progress'. For 'least open tickets', exclude zero-ticket "
            "employees and keep every person tied at the lowest positive count."
        )
        sql_query = _clean_sql(ask_llm(correction_prompt, question))

    if asks_about_open_tickets:
        exact_open_status = re.search(r"\bstatus\s*=\s*['\"]open['\"]", sql_query, re.IGNORECASE)
        counts_in_progress = re.search(r"\bin\s*\([^)]*['\"]in progress['\"]", sql_query, re.IGNORECASE)
        if not exact_open_status or counts_in_progress:
            raise ValueError(
                "Could not generate an unambiguous open-ticket query. "
                "The query must count status = 'Open' only, not 'In Progress'."
            )
    return sql_query


def validate_read_only_sql(sql_query: str) -> str:
    """Allow one read-only SELECT, including a SELECT query introduced by WITH."""
    cleaned = _clean_sql(sql_query)
    starts_select = cleaned.lower().startswith("select")
    starts_with_cte = cleaned.lower().startswith("with") and re.search(r"\bselect\b", cleaned, re.IGNORECASE)
    if not (starts_select or starts_with_cte):
        raise ValueError("Only SELECT queries are allowed. A WITH clause is allowed only when it leads to SELECT.")
    if FORBIDDEN_SQL_PATTERN.search(cleaned):
        raise ValueError("Destructive SQL is blocked. Only read-only SELECT statements are allowed.")
    if ";" in cleaned.rstrip(";"):
        raise ValueError("Only one SQL statement may be submitted.")
    return cleaned


def database_tool_node_llm(state: AgentState) -> AgentState:
    """Step 1: generate SQL only. Execution happens later, after approval."""
    question = state.get("resolved_question", state["question"])
    sql_query = generate_sql_query(question)
    sql_query = validate_read_only_sql(sql_query)
    return {"sql_query": sql_query, "query_result": [], "sql_decision": "pending"}


def execute_approved_sql_node(state: AgentState) -> AgentState:
    """Execute the approved or human-edited SQL after the approval interrupt has completed."""
    sql_query = validate_read_only_sql(state["sql_query"])
    database_uri = DATABASE_PATH.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True, timeout=30)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(sql_query).fetchall()
    return {"sql_query": sql_query, "query_result": [dict(row) for row in rows]}


def approve_sql_node(state: AgentState) -> AgentState:
    """Interrupt before SQL execution and handle approve/edit/reject/redirect decisions."""
    payload = {
        "type": "approve_sql",
        "question": state.get("question", ""),
        "resolved_question": state.get("resolved_question", state.get("question", "")),
        "sql": state.get("sql_query", ""),
        "validation_error": state.get("sql_validation_error", ""),
        "allowed_decisions": ["approve", "edit", "reject", "redirect"],
    }

    # IMPORTANT: there is no SQL or database call before this interrupt.
    resume = interrupt(payload)
    decision = str(resume.get("decision", "")).strip().lower()

    if decision == "approve":
        return {"interrupt_payload": payload, "sql_decision": "approve"}
    if decision == "edit":
        edited_sql = str(resume.get("sql", "")).strip()
        try:
            validated_sql = validate_read_only_sql(edited_sql)
        except ValueError as error:
            # Keep the thread recoverable: show the guard error and ask the human to edit again.
            return {
                "sql_decision": "invalid_edit",
                "sql_validation_error": str(error),
            }
        return {
            "interrupt_payload": payload,
            "sql_decision": "edit",
            "sql_query": validated_sql,
            "sql_validation_error": "",
        }
    if decision == "reject":
        reason = str(resume.get("reason", "The human reviewer rejected the query.")).strip()
        return {
            "interrupt_payload": payload,
            "sql_decision": "reject",
            "rejection_reason": reason,
        }
    if decision == "redirect":
        instruction = str(resume.get("instruction", "")).strip()
        if not instruction:
            raise ValueError("A redirect requires a new instruction.")

        # Step 2: preserve history and the original question, replace the resolved
        # plan, clear the old SQL/result, and return to SQL generation.
        return Command(
            goto="database_tool_node",
            update={
                "interrupt_payload": payload,
                "sql_decision": "redirect",
                "redirect_instruction": instruction,
                "resolved_question": instruction,
                "sql_query": "",
                "query_result": [],
            },
        )

    raise ValueError("Invalid SQL review decision. Use approve, edit, reject, or redirect.")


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

    # Step 1 evidence marker: the natural-language answer is a draft until review_answer_node resumes with accept/revise.
    return {"draft_answer": answer, "final_response": ""}


def format_rejected_response_node(state: AgentState) -> AgentState:
    """Explain a rejected SQL request without executing it or inventing database rows."""
    reason = state.get("rejection_reason", "The query was rejected")
    answer = ask_llm(
        "Answer the user in concise natural language. Explain that the proposed SQL query was rejected and include the reason. Do not claim database results.",
        f"User question: {state.get('question', '')}\nRejection reason: {reason}",
    )
    return {"draft_answer": answer, "final_response": ""}


def review_answer_node(state: AgentState) -> AgentState:
    """Interrupt before the final answer is returned and support accept/revise decisions."""
    payload = {
        "type": "review_answer",
        "draft_answer": state.get("draft_answer", state.get("final_response", "")),
        "allowed_decisions": ["accept", "revise"],
    }

    # IMPORTANT: no final reply is delivered before this interrupt resumes.
    resume = interrupt(payload)
    decision = str(resume.get("decision", "")).strip().lower()

    if decision == "accept":
        answer = state.get("draft_answer", state.get("final_response", ""))
        return {
            "interrupt_payload": payload,
            "answer_decision": "accept",
            "final_response": answer,
        }

    if decision == "revise":
        feedback = str(resume.get("feedback", "")).strip()
        if not feedback:
            raise ValueError("A revision requires feedback.")
        revised = ask_llm(
            "You revise the answer based on the given feedback. Do not rewrite the SQL or explain it.",
            f"Original answer: {state.get('draft_answer', state.get('final_response', ''))}\nFeedback: {feedback}",
        )
        return {
            "interrupt_payload": payload,
            "answer_decision": "revise",
            "revision_feedback": feedback,
            "draft_answer": revised,
            "final_response": "",
        }

    raise ValueError("Invalid answer review decision. Use accept or revise.")

# Step 2 safety: SQLite itself is read-only (`mode=ro`).
