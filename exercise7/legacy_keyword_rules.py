"""Reference only: the earlier keyword/rule-based logic, replaced by LLM reasoning.

Nothing in the workflow imports this file. It is kept to show how the solution
evolved from hardcoded keyword matching to LLM-driven understanding.
"""
from __future__ import annotations

import re

# Old entry_node routing: a question went to the database only if it contained one of these words.
DATABASE_TERMS = (
    "ticket",
    "employee",
    "project",
    "client",
    "certification",
    "urgent",
    "assigned",
    "open",
)


def _priority_phrase(question: str) -> str | None:
    """Detect which priority level the user is asking about, if any."""
    q = question.lower()
    if "lowest" in q or "least urgent" in q or "least critical" in q:
        return "least urgent"
    if "urgent" in q or "critical" in q:
        return "most urgent"
    if "high" in q and "priority" in q:
        return "high priority"
    if "medium" in q and "priority" in q:
        return "medium priority"
    if "low" in q and "priority" in q:
        return "low priority"
    return None


_PRIORITY_PHRASE_TO_VALUE = {
    "most urgent": "critical",
    "least urgent": "low",
    "high priority": "high",
    "medium priority": "medium",
    "low priority": "low",
}


def _apply_priority_fix(question: str, rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Normalize urgent/priority requests so they use business severity instead of text sorting."""
    if not rows:
        return rows

    phrase = _priority_phrase(question)
    if phrase is None:
        return rows

    priority_rank = {"critical": 4, "high": 3, "medium": 2, "low": 1}

    target_value = _PRIORITY_PHRASE_TO_VALUE[phrase]
    if any(str(row.get("priority", "")).lower() == target_value for row in rows):
        rows = [row for row in rows if str(row.get("priority", "")).lower() == target_value]

    reverse = phrase != "least urgent"
    return sorted(rows, key=lambda row: priority_rank.get(str(row.get("priority", "")).lower(), 0), reverse=reverse)


def _fallback_project_lookup(question: str) -> str | None:
    """Handle project-name questions where the user says 'Project X' but the database stores just 'X'."""
    q = question.strip()
    if "project" not in q.lower():
        return None

    cleaned = q
    cleaned = re.sub(r"^(how many open tickets does|what is|show|give me|tell me|which|how many|does|the)", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^\s*project\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+(have|has|with|for|is|are|about|on|in)\b.*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip().strip("?").strip()

    return cleaned or None


def _summarize_row(row: dict[str, object], question: str) -> str:
    """Convert a single database result into a natural-language sentence."""
    question_lower = question.lower()

    if "assigned" in question_lower and "who" in question_lower:
        name = row.get("name", row.get("owner", "the assigned employee"))
        return f"The assigned employee is {name}."

    if "lowest" in question_lower and "priority" in question_lower:
        ticket_id = row.get("ticket_id", "this ticket")
        priority = row.get("priority", "unknown")
        owner = row.get("owner", "unknown")
        return (
            f"The lowest priority ticket is {ticket_id} with {priority} priority. "
            f"It is assigned to {owner}."
        )

    priority_phrase = _priority_phrase(question_lower)
    if "ticket" in question_lower and priority_phrase:
        ticket_id = row.get("ticket_id", "this ticket")
        priority = row.get("priority", "unknown")
        status = row.get("status", "unknown")
        owner = row.get("owner", "unknown")
        return (
            f"The {priority_phrase} ticket is {ticket_id} with {priority} priority. "
            f"Its status is {status} and it is assigned to {owner}."
        )

    if "employee" in question_lower and "most open tickets" in question_lower:
        name = row.get("name", "the employee")
        count = row.get("open_ticket_count", row.get("open_tickets", "an unknown number"))
        return f"The employee with the most open tickets is {name} with {count} open tickets."

    if "project" in question_lower and "open tickets" in question_lower:
        project_name = row.get("project_name", "the project")
        count = row.get("open_tickets", "an unknown number")
        return f"{project_name} has {count} open tickets."

    if "certification" in question_lower:
        cert_name = row.get("certification_name", "the requested certification")
        return f"The available certification is {cert_name}."

    if "ticket" in question_lower and "assigned" in question_lower:
        name = row.get("name", row.get("owner", "the assigned employee"))
        return f"The ticket is assigned to {name}."

    parts = [f"{key.replace('_', ' ')}: {value}" for key, value in row.items() if value is not None]
    if not parts:
        return "I found a matching record, but there was no readable data in it."
    return "I found the following result: " + "; ".join(parts) + "."


def _bullet_line(row: dict[str, object]) -> str:
    """Render one row as a single bullet line with its readable fields."""
    parts = [f"{key.replace('_', ' ')}: {value}" for key, value in row.items() if value is not None]
    return "- " + ", ".join(parts)


def _natural_language_response(question: str, results: list[dict[str, object]]) -> str:
    """Convert a database result list into a natural-language answer for the end user."""
    if not results:
        return "I did not find any matching records in the database."

    if len(results) == 1:
        return _summarize_row(results[0], question)

    question_lower = question.lower()
    priority_phrase = _priority_phrase(question_lower)
    if priority_phrase:
        intro = f"The {priority_phrase} tickets are:"
    elif "certification" in question_lower:
        intro = "The available certifications are:"
    elif "ticket" in question_lower and "priority" in question_lower:
        intro = "The matching tickets are:"
    else:
        intro = "I found these matches:"

    bullets = "\n".join(_bullet_line(row) for row in results)
    return f"{intro}\n{bullets}"
