"""Build and compile the LangGraph workflow by wiring together all the nodes."""
from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from database_tool_node import (
    approve_sql_node,
    database_tool_node_llm,
    execute_approved_sql_node,
    format_rejected_response_node,
    format_response_node,
    review_answer_node,
)
from entry_node import entry_node, route_after_entry
from followup_node import context_response_node, resolve_followup_node, route_after_followup
from rag_node import RAG_node
from state import AgentState


def route_after_sql_review(state: AgentState) -> str:
    """Route approved/edited SQL to execution; reject or redirect without executing it."""
    decision = state.get("sql_decision")
    if decision in {"approve", "edit"}:
        return "execute_approved_sql_node"
    if decision == "reject":
        return "format_rejected_response_node"
    if decision == "redirect":
        # Redirect is returned directly from approve_sql_node as
        # Command(goto="database_tool_node", update=...).
        return "database_tool_node"
    if decision == "invalid_edit":
        return "approve_sql_node"
    raise ValueError("Missing SQL review decision.")


def route_after_answer_review(state: AgentState) -> str:
    """Accept finishes the turn; revise interrupts for answer review again."""
    return END if state.get("answer_decision") == "accept" else "review_answer_node"


def build_workflow():
    """Build memory and human-in-the-loop supervised workflow."""
    workflow = StateGraph(AgentState)
    workflow.add_node("resolve_followup_node", resolve_followup_node)
    workflow.add_node("context_response_node", context_response_node)
    workflow.add_node("entry_node", entry_node)
    workflow.add_node("database_tool_node", database_tool_node_llm)
    workflow.add_node("approve_sql_node", approve_sql_node)
    workflow.add_node("execute_approved_sql_node", execute_approved_sql_node)
    workflow.add_node("format_response_node", format_response_node)
    workflow.add_node("format_rejected_response_node", format_rejected_response_node)
    workflow.add_node("review_answer_node", review_answer_node)
    workflow.add_node("RAG_node", RAG_node)

    workflow.add_edge(START, "resolve_followup_node")
    workflow.add_conditional_edges("resolve_followup_node", route_after_followup)
    workflow.add_conditional_edges("entry_node", route_after_entry)

    workflow.add_edge("database_tool_node", "approve_sql_node")
    workflow.add_conditional_edges("approve_sql_node", route_after_sql_review)
    workflow.add_edge("execute_approved_sql_node", "format_response_node")
    workflow.add_edge("format_response_node", "review_answer_node")
    workflow.add_edge("format_rejected_response_node", "review_answer_node")

    workflow.add_edge("context_response_node", "review_answer_node")
    workflow.add_edge("RAG_node", "review_answer_node")
    workflow.add_conditional_edges("review_answer_node", route_after_answer_review)

    return workflow.compile(checkpointer=InMemorySaver())


def invoke_with_memory(graph, question: str, thread_id: str) -> dict:
    """Send a new turn and return either a completion or a pending interrupt."""
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke(
        {"question": question, "messages": [HumanMessage(content=question)]},
        config,
    )
    state = graph.get_state(config)
    interrupts = tuple(state.tasks) if hasattr(state, "tasks") else ()
    interrupt_values = []
    for task in interrupts:
        interrupt_values.extend(getattr(task, "interrupts", ()) or ())

    if interrupt_values:
        payload = getattr(interrupt_values[0], "value", {})
        return {"status": "interrupted", "interrupt": payload, "state": result}

    final_response = result.get("final_response", "")
    if final_response:
        graph.update_state(config, {"messages": [AIMessage(content=final_response)]})
    return {"status": "completed", "final_response": final_response, "state": result}


def resume_with_memory(graph, thread_id: str, decision: dict) -> dict:
    """Resume the current interrupt with the same thread ID."""
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke(Command(resume=decision), config)
    state = graph.get_state(config)

    interrupt_values = []
    for task in getattr(state, "tasks", ()):
        interrupt_values.extend(getattr(task, "interrupts", ()) or ())

    if interrupt_values:
        payload = getattr(interrupt_values[0], "value", {})
        return {"status": "interrupted", "interrupt": payload, "state": result}

    final_response = result.get("final_response", "")
    if final_response:
        graph.update_state(config, {"messages": [AIMessage(content=final_response)]})
    return {"status": "completed", "final_response": final_response, "state": result}
