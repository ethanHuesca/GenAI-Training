"""Step 1 of exercise 3: create a vector index from synthetic_knowledge_items.csv."""

from __future__ import annotations

import argparse
import csv
import os
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


DEFAULT_CSV_PATH = Path(__file__).parent / "archive" / "synthetic_knowledge_items.csv"
DEFAULT_CHROMA_DIR = Path(__file__).parent / "index_chroma"


def load_env_from_file(env_path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file into environment variables."""
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()

        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and value:
            os.environ.setdefault(key, value)

# Function for loading documents from the CSV file"
def load_documents_from_csv(csv_path: Path) -> list[Document]:
    """Convert each CSV row into a document for indexing."""
    documents: list[Document] = []

    with csv_path.open("r", encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)

        for idx, row in enumerate(reader, start=1):
            text = (row.get("ki_text") or "").strip()
            topic = (row.get("ki_topic") or "").strip()

            if not text:
                continue

            documents.append(
                Document(
                    page_content=text,
                    metadata={
                        "row_id": idx,
                        "topic": topic,
                        "source": csv_path.name,
                    },
                )
            )

    return documents

# Function for chunking documents into smaller pieces for better retrieval performance
def chunk_documents(documents: list[Document], chunk_size: int, chunk_overlap: int) -> list[Document]:
    """Split documents into chunks to improve retrieval quality later."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return splitter.split_documents(documents)

# Function for getting the embedding model. It converts text into numbers (vectors) that Chroma can store and compare.
def get_embeddings_model() -> HuggingFaceEmbeddings:
    """Embedding model used by Chroma."""
    return HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")

# Function for building the index using Chroma vector store.
def build_chroma_index(chunks: list[Document], persist_dir: Path) -> None:
    persist_dir.mkdir(parents=True, exist_ok=True)
    embeddings = get_embeddings_model()

    Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=str(persist_dir),
        collection_name="synthetic_knowledge_items",
    )

# Function for reading command-line arguments for the script.
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Step 1: build a vector index from the CSV dataset")
    parser.add_argument(
        "--csv-path",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help="Path to synthetic_knowledge_items.csv",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=900,
        help="Chunk size in characters",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=150,
        help="Chunk overlap in characters",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not args.csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {args.csv_path}")

    documents = load_documents_from_csv(args.csv_path)
    chunks = chunk_documents(documents, chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)

    build_chroma_index(chunks, DEFAULT_CHROMA_DIR)
    print(f"Chroma index created at: {DEFAULT_CHROMA_DIR}")

    print(f"Rows loaded: {len(documents)}")
    print(f"Chunks indexed: {len(chunks)}")


if __name__ == "__main__":
    main()


# =============================================================================
# STEP 2: Query the index and retrieve context
# =============================================================================

"""Step 2 of exercise 3: Create a python function to query your index and retrieve the context from it.

*Function must receive a string or embeddings vector or both as input and return a string.*

*Function must implement similarity search or vector search or hybrid*
"""

# Function receives a query string, searches the Chroma index using similarity
# search (vector search), and returns the most relevant chunks as a string.
def query_index(query: str, num_results: int = 4) -> str:
    """Query the Chroma index using similarity search and return context as a string.

    Args:
        query: The question or search string.
        num_results: How many chunks to retrieve (default: 4).

    Returns:
        A formatted string with the retrieved context chunks.
    """
    # Load the same embedding model used when building the index
    embeddings = get_embeddings_model()

    # Load the Chroma index from disk
    vector_store = Chroma(
        persist_directory=str(DEFAULT_CHROMA_DIR),
        embedding_function=embeddings,
        collection_name="synthetic_knowledge_items",
    )

    # Similarity search: your query becomes a vector, Chroma finds the closest chunks
    retrieved_docs = vector_store.similarity_search(query, k=num_results)

    if not retrieved_docs:
        return "No relevant documents found in the index."

    # Combine all retrieved chunks into one context string
    context_string = ""
    for idx, doc in enumerate(retrieved_docs, start=1):
        topic = doc.metadata.get("topic", "Unknown Topic")
        content = doc.page_content
        context_string += f"--- Result {idx} (Topic: {topic}) ---\n{content}\n\n"

    return context_string

# =============================================================================
# STEP 3: Use the retrieved information from your index in your prompt
# =============================================================================

"""Step 3 of exercise 3: Use the retrieved information from your index in your prompt. 
Create a smart prompt for the LLM to use; inject the context there. The LLM must respond every question based on the context, if context does not have enough information, just respond "I don't Know". 


**Note**
Prompt must be set to only answer questions based on the provided file. If the question if out of scope, LLM must say it in the answer.

- For example: Q: "How is the weather in Mexico?", A: "I don't know, that is no part of my context"
"""

from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate

# Function for Step 3: Answer questions using Groq with grounded context
def answer_question(question: str, num_results: int = 4) -> str:
    """Answer a question using retrieved context from the Chroma index and Groq LLM.
    
    This function:
    1. Retrieves relevant context from the index (Step 2)
    2. Sends the context + question to Groq with a grounded prompt
    3. Returns only answers based on the provided context (no hallucinations)
    
    Args:
        question: The user's question.
        num_results: Number of chunks to retrieve for context (default: 4).
    
    Returns:
        The LLM's grounded answer based only on the retrieved context.
    """
    # Step 1: Load .env from this folder (if present), then read API key
    load_env_from_file(Path(__file__).parent / ".env")

    # Step 2: Get API key from environment variable
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise EnvironmentError(
            "GROQ_API_KEY environment variable is not set. "
            "Please set it before running: setx GROQ_API_KEY 'your_key_here'"
        )
    
    # Step 3: Retrieve context from the index
    context = query_index(question, num_results=num_results)
    
    # Step 4: Create a grounded prompt that enforces answering only from the context
    prompt_template = ChatPromptTemplate.from_template(
        """You are an IT support assistant. Answer ONLY using the provided context.

IMPORTANT RULES:
1. If the answer is found in the context, provide a clear and helpful answer.
2. If the answer is NOT in the context, respond exactly: "I don't know, that is not part of my context"
3. Do NOT use outside knowledge or make assumptions.
4. Keep answers concise and factual.

CONTEXT:
{context}

QUESTION:
{question}

ANSWER:"""
    )
    
    # Step 5: Initialize Groq LLM
    llm = ChatGroq(
        model=os.getenv("MODEL_NAME", "openai/gpt-oss-20b"),
        api_key=groq_api_key,
        temperature=0  # 0 = deterministic, no creativity (good for grounded answers)
    )
    
    # Step 6: Create the chain and invoke
    chain = prompt_template | llm
    response = chain.invoke({"context": context, "question": question})
    
    # Return the answer as a string
    return response.content

