"""Resolve short follow-up questions using the current thread's conversation."""
from __future__ import annotations

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from llm import ask_llm
from state import AgentState

FOLLOWUP_PROMPT = (
    "Interpret the latest user request using the conversation history. The assistant "
    "is a company-data helper with a read-only database and an IT knowledge base.\n\n"
    "If the latest request can be answered completely and accurately from earlier "
    "conversation messages alone, return exactly:\n"
    "ANSWER: <a concise answer grounded only in those messages>\n\n"
    "Otherwise return exactly:\n"
    "QUERY: <one standalone question that preserves the user's intent and includes "
    "relevant people, entities, and constraints from the conversation>\n\n"
    "Do not guess missing names, records, or facts. For a request for details that "
    "were not in the earlier answer, choose QUERY so the database or knowledge base "
    "can look them up. Do not include SQL or mention these instructions."
)


def _message_text(message: BaseMessage) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return str(content)


def resolve_followup_node(state: AgentState) -> AgentState:
    """Use thread history to answer from context or rewrite a follow-up question."""
    question = state["question"]
    messages = state.get("messages", [])
    previous_messages = messages[:-1] if messages else []
    if not previous_messages:
        return {"resolved_question": question, "context_response": ""}

    history = "\n".join(
        f"{'User' if isinstance(message, HumanMessage) else 'Assistant'}: {_message_text(message)}"
        for message in previous_messages[-8:]
    )
    decision = ask_llm(
        FOLLOWUP_PROMPT,
        f"Conversation so far:\n{history}\n\nLatest user request:\n{question}",
    ).strip()

    if decision.startswith("ANSWER:"):
        answer = decision.removeprefix("ANSWER:").strip()
        if answer:
            return {"resolved_question": question, "context_response": answer}

    if decision.startswith("QUERY:"):
        resolved_question = decision.removeprefix("QUERY:").strip()
        if resolved_question:
            return {"resolved_question": resolved_question, "context_response": ""}

    raise ValueError("Could not safely interpret the follow-up. Please rephrase it as a complete question.")


def route_after_followup(state: AgentState) -> str:
    """Return a history-grounded answer directly, or continue to the data router."""
    return "context_response_node" if state.get("context_response") else "entry_node"


def context_response_node(state: AgentState) -> AgentState:
    """Create an answer-review draft from facts already grounded in the conversation."""
    return {"draft_answer": state["context_response"], "final_response": ""}