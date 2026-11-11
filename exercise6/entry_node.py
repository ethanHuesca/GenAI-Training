"""Entry node: the LLM decides whether a question needs the database tool or the RAG tool."""
from __future__ import annotations

from typing import Literal

from database import get_database_schema
from llm import ask_llm
from state import AgentState

ROUTER_PROMPT = (
    "You are a router. Decide which data source can answer the user's question.\n\n"
    "DATABASE: a company SQL database with these tables and values:\n{schema}\n\n"
    "KNOWLEDGE_BASE: IT-support and company how-to articles "
    "(device setup, email, VPN, passwords, software, policies).\n\n"
    "Understand the meaning of the question, including synonyms and paraphrases, "
    "not just exact words. Reply with exactly one word: DATABASE or KNOWLEDGE_BASE."
)


def entry_node(state: AgentState) -> AgentState:
    """Ask the LLM whether the question needs database information."""
    decision = ask_llm(
        ROUTER_PROMPT.format(schema=get_database_schema()),
        state.get("resolved_question", state["question"]),
    )
    return {"needs_tool": "DATABASE" in decision.upper()}


def route_after_entry(state: AgentState) -> Literal["database_tool_node", "RAG_node"]:
    """Choose the next node: the SQL database tool, or the RAG knowledge-base tool."""
    if state.get("needs_tool", False):
        return "database_tool_node"
    return "RAG_node"
