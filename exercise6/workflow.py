"""Build and compile the LangGraph workflow by wiring together all the nodes."""
from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from database_tool_node import database_tool_node_llm, format_response_node
from entry_node import entry_node, route_after_entry
from followup_node import context_response_node, resolve_followup_node, route_after_followup
from rag_node import RAG_node
from state import AgentState


def build_workflow():
    """Build the workflow with an in-memory checkpointer for short-term memory."""
    workflow = StateGraph(AgentState)
    workflow.add_node("resolve_followup_node", resolve_followup_node)
    workflow.add_node("context_response_node", context_response_node)
    workflow.add_node("entry_node", entry_node)
    workflow.add_node("database_tool_node", database_tool_node_llm)
    workflow.add_node("format_response_node", format_response_node)
    workflow.add_node("RAG_node", RAG_node)
    workflow.add_edge(START, "resolve_followup_node")
    workflow.add_conditional_edges("resolve_followup_node", route_after_followup)
    workflow.add_conditional_edges("entry_node", route_after_entry)
    workflow.add_edge("database_tool_node", "format_response_node")
    workflow.add_edge("format_response_node", END)
    workflow.add_edge("RAG_node", END)
    return workflow.compile(checkpointer=InMemorySaver())


def invoke_with_memory(graph, question: str, thread_id: str) -> dict:
    """Resolve a turn using thread history and checkpoint both sides of the reply."""
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke(
        {"question": question, "messages": [HumanMessage(content=question)]},
        config,
    )
    graph.update_state(
        config,
        {"messages": [AIMessage(content=result["final_response"])]},
    )
    return result
