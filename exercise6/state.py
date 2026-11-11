"""LangGraph state shared between every node in the workflow."""
from __future__ import annotations

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    """Information carried between LangGraph nodes."""

    messages: Annotated[list[AnyMessage], add_messages]
    question: str
    resolved_question: str
    context_response: str
    needs_tool: bool
    sql_query: str
    query_result: list[dict[str, object]]
    rag_context: str
    final_response: str
