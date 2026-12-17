"""Challenge 1 tool node: answer non-database questions using RAG over the exercise 3 vector index."""
from __future__ import annotations

from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from config import RAG_COLLECTION_NAME, RAG_INDEX_DIR
from llm import ask_llm
from state import AgentState

_rag_vector_store: Chroma | None = None
_RELEVANCE_RETRY_THRESHOLD = 0.35
_UNKNOWN_ANSWERS = {
    "i don't know.",
    "i don't know",
    "i don't know, that is not part of my context",
    "i don't know, that is no part of my context",
}


def _is_unknown_answer(answer: str) -> bool:
    normalized = " ".join(answer.strip().lower().split())
    return normalized in _UNKNOWN_ANSWERS


def _get_rag_vector_store() -> Chroma:
    """Load the exercise 3 Chroma index once and reuse it across questions."""
    global _rag_vector_store
    if _rag_vector_store is None:
        embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
        _rag_vector_store = Chroma(
            persist_directory=str(RAG_INDEX_DIR),
            embedding_function=embeddings,
            collection_name=RAG_COLLECTION_NAME,
        )
    return _rag_vector_store


def RAG_node(state: AgentState) -> AgentState:
    """Answer non-database questions using retrieval-augmented generation (RAG)."""
    question = state.get("resolved_question", state["question"])
    vector_store = _get_rag_vector_store()
    scored_docs = vector_store.similarity_search_with_relevance_scores(question, k=4)
    retrieved_docs = [document for document, _ in scored_docs]

    if not retrieved_docs:
        return {
            "rag_context": "",
            "draft_answer": "I don't know. I could not find that in the knowledge base.",
            "final_response": "",
        }

    context = "\n\n".join(
        f"[Topic: {doc.metadata.get('topic', 'Unknown')}]\n{doc.page_content}"
        for doc in retrieved_docs
    )

    prompt = (
        "You are an IT support assistant. Answer using ONLY the supplied document excerpts. "
        "The user may describe the same concept with different words (for example, 'set up email on my phone' "
        "means configuring company email on a mobile device). Read all excerpts and check their meaning, "
        "not just exact word matches. If any excerpt answers the question, give the relevant steps or facts "
        "in a concise, helpful answer. Say exactly 'I don't know.' only when none of the excerpts contains "
        "information that answers the question. Do not invent missing details.\n\n"
        "DOCUMENT EXCERPTS:\n" + context
    )
    answer = ask_llm(prompt, question)

    best_relevance = max(score for _, score in scored_docs)
    if _is_unknown_answer(answer) and best_relevance >= _RELEVANCE_RETRY_THRESHOLD:
        retry_prompt = (
            "Your previous draft said you did not know, but the retrieval system found highly relevant "
            "documents below. Re-read them carefully for paraphrases and answer the user's question using "
            "only facts stated there. Do not repeat an uncertainty response if the answer is present. "
            "If the excerpts truly do not answer it, reply exactly 'I don't know.'\n\n"
            "RELEVANCE SCORES (higher is more relevant):\n"
            + "\n".join(f"{score:.3f}" for _, score in scored_docs)
            + "\n\nDOCUMENT EXCERPTS:\n"
            + context
        )
        answer = ask_llm(retry_prompt, question)

    return {
        "rag_context": context,
        "draft_answer": answer,
        "final_response": "",
    }
