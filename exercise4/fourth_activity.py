"""Exercise 4 - Step 1: Build a custom index from multi-format documents.

This script:
1) Reads documents from the archive folder (.pdf, .docx, .txt, .json, .md)
2) Extracts text + custom metadata fields
3) Chunks the content
4) Builds a Chroma vector index
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter


DEFAULT_ARCHIVE_DIR = Path(__file__).parent / "archive"
DEFAULT_INDEX_DIR = Path(__file__).parent / "index_chroma"
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".json", ".md"}


def detect_topic_from_filename(file_path: Path) -> str:
    """Infer topic from the filename prefix (cleaning, pets, metal music, transformers, world cup)."""
    name_parts = file_path.stem.split("_")
    return name_parts[0].lower() if name_parts else "unknown"


# Function to read author metadata from JSON documents.
def extract_author_from_json_payload(payload: dict) -> str:
    """Try common author keys in JSON; fallback to Unknown if missing."""
    for key in ("author", "Author", "created_by", "owner"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "Unknown"


# Function to read text and markdown documents using the file path function.
def read_txt_or_md(file_path: Path) -> tuple[str, int, str]:
    """Read plain text/markdown files and return (content, pages, author)."""
    content = file_path.read_text(encoding="utf-8", errors="ignore").strip()

    # For plain text files, we estimate pages from character length.
    estimated_pages = max(1, len(content) // 2500 + (1 if len(content) % 2500 else 0))
    return content, estimated_pages, "Unknown"


# Function to read JSON documents using the json function.
def read_json(file_path: Path) -> tuple[str, int, str]:
    """Read JSON files and convert them to searchable text."""
    with file_path.open("r", encoding="utf-8") as file:
        payload = json.load(file)

    # Keep JSON readable while preserving structure for the index text field.
    content = json.dumps(payload, ensure_ascii=True, indent=2)
    author = extract_author_from_json_payload(payload) if isinstance(payload, dict) else "Unknown"

    estimated_pages = max(1, len(content) // 2500 + (1 if len(content) % 2500 else 0))
    return content, estimated_pages, author


# Function to read Word .docx documents using the document function.
def read_docx(file_path: Path) -> tuple[str, int, str]:
    """Read Word documents (.docx)."""
    # Imported here so users can still run non-docx workloads without this package.
    from docx import Document as DocxDocument

    doc = DocxDocument(str(file_path))
    paragraphs = [paragraph.text for paragraph in doc.paragraphs if paragraph.text.strip()]
    content = "\n".join(paragraphs).strip()

    # Approximate pages from amount of extracted text.
    estimated_pages = max(1, len(content) // 2500 + (1 if len(content) % 2500 else 0))
    return content, estimated_pages, "Unknown"


# Function to read PDF documents using the PdfReader function.
def read_pdf(file_path: Path) -> tuple[str, int, str]:
    """Read PDF files and return extracted text with exact page count."""
    # Imported here so dependency is only needed when processing PDFs.
    from pypdf import PdfReader

    reader = PdfReader(str(file_path))

    # Main loop: extract text page-by-page from the PDF.
    page_texts: list[str] = []
    for page in reader.pages:
        page_texts.append(page.extract_text() or "")

    content = "\n".join(page_texts).strip()
    page_count = len(reader.pages)
    return content, max(1, page_count), "Unknown"


# Function to route each file extension to the correct reader.
def read_file_content(file_path: Path) -> tuple[str, int, str]:
    """Dispatch reading logic by extension and return (content, number_of_pages, author)."""
    extension = file_path.suffix.lower()

    if extension in {".txt", ".md"}:
        return read_txt_or_md(file_path)
    if extension == ".json":
        return read_json(file_path)
    if extension == ".docx":
        return read_docx(file_path)
    if extension == ".pdf":
        return read_pdf(file_path)

    return "", 0, "Unknown"


# Function to loop through the archive and build custom document objects.
def load_documents_from_archive(archive_dir: Path) -> list[Document]:
    """Load all supported files and map them to custom-index Document objects."""
    documents: list[Document] = []

    # Main archive loop: scan every file and process only supported extensions.
    for file_path in sorted(archive_dir.iterdir()):
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue

        content, number_of_pages, author = read_file_content(file_path)
        if not content.strip():
            continue

        # Custom metadata fields requested by exercise.
        metadata = {
            "document_name": file_path.name,
            "number_of_pages": int(number_of_pages),
            "author": author,
            "topic": detect_topic_from_filename(file_path),
            "content": content,
        }

        # Store content in page_content (for embeddings) and metadata (for filtering/display).
        documents.append(Document(page_content=content, metadata=metadata))

    return documents


# Function to split large documents into smaller chunks for retrieval.
def chunk_documents(documents: list[Document], chunk_size: int, chunk_overlap: int) -> list[Document]:
    """Split documents into chunks so retrieval can target precise sections."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return splitter.split_documents(documents)


# Function to create the embedding model used for the vector index.
def get_embeddings_model() -> HuggingFaceEmbeddings:
    """Embedding model used to convert text into vectors for Chroma."""
    return HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")


# Function to create and save the Chroma index on disk.
def build_chroma_index(chunks: list[Document], persist_dir: Path) -> None:
    """Create and persist the custom Chroma index on disk."""
    persist_dir.mkdir(parents=True, exist_ok=True)
    embeddings = get_embeddings_model()

    # Index creation command: stores vectors + metadata in Chroma.
    Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=str(persist_dir),
        collection_name="exercise4_custom_index",
    )


# Function to read command-line arguments for archive, index, and chunk settings.
def parse_args() -> argparse.Namespace:
    """Read script arguments for archive/index paths and chunk settings."""
    parser = argparse.ArgumentParser(description="Exercise 4 Step 1: Build custom Chroma index")
    parser.add_argument(
        "--archive-dir",
        type=Path,
        default=DEFAULT_ARCHIVE_DIR,
        help="Path to archive folder with input documents.",
    )
    parser.add_argument(
        "--index-dir",
        type=Path,
        default=DEFAULT_INDEX_DIR,
        help="Path where Chroma index will be stored.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=900,
        help="Chunk size in characters.",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=150,
        help="Chunk overlap in characters.",
    )
    return parser.parse_args()


# Function to run the Step 1 pipeline: load files, chunk content, and build the index.
def main() -> None:
    """Run Step 1 pipeline: load files -> chunk -> embed -> index."""
    args = parse_args()

    if not args.archive_dir.exists():
        raise FileNotFoundError(f"Archive directory not found: {args.archive_dir}")

    # 1) Read and normalize all source files into custom document objects.
    documents = load_documents_from_archive(args.archive_dir)
    if not documents:
        raise ValueError("No supported documents with extractable content were found.")

    # 2) Split into smaller chunks for better retrieval quality later.
    chunks = chunk_documents(documents, chunk_size=args.chunk_size, chunk_overlap=args.chunk_overlap)

    # 3) Build and save the vector index.
    build_chroma_index(chunks, args.index_dir)

    # 4) Print a simple summary so you can verify ingestion happened.
    unique_topics = sorted({doc.metadata.get("topic", "unknown") for doc in documents})
    print(f"Index created at: {args.index_dir}")
    print(f"Documents loaded: {len(documents)}")
    print(f"Chunks indexed: {len(chunks)}")
    print(f"Topics detected: {', '.join(unique_topics)}")


# =============================================================================
# STEP 2: Query index, rank results, and return best document + best chunk
# =============================================================================

# Function to load the existing Chroma index from disk for retrieval.
def load_chroma_index(index_dir: Path) -> Chroma:
    """Load the persisted Chroma collection used in Step 1."""
    if not index_dir.exists():
        raise FileNotFoundError(f"Index directory not found: {index_dir}. Run Step 1 first.")

    return Chroma(
        persist_directory=str(index_dir),
        embedding_function=get_embeddings_model(),
        collection_name="exercise4_custom_index",
    )


# Function to build a simple keyword bank from topics/files for out-of-scope checks.
def build_scope_keywords(archive_dir: Path) -> set[str]:
    """Create a keyword set from known topics and filenames in the archive."""
    keywords = {
        "clean", "cleaning", "routine", "hygiene", "checklist",
        "metal", "music", "album", "band", "song",
        "pet", "pets", "dog", "cat", "care", "training",
        "transformer", "transformers", "autobot", "decepticon", "cybertron", "robot",
        "world", "cup", "worldcup", "fifa", "soccer", "football",
    }

    if not archive_dir.exists():
        return keywords

    # Add tokens from actual filenames so scope detection adapts to your dataset.
    for file_path in archive_dir.iterdir():
        if not file_path.is_file():
            continue
        tokens = re.split(r"[^a-zA-Z0-9]+", file_path.stem.lower())
        for token in tokens:
            if len(token) >= 3:
                keywords.add(token)

    return keywords


# Function to decide if a query is in-scope before touching the vector index.
def is_query_in_scope(query_text: str, archive_dir: Path = DEFAULT_ARCHIVE_DIR) -> bool:
    """Return True when query appears related to known dataset topics."""
    query_tokens = {
        token
        for token in re.split(r"[^a-zA-Z0-9]+", query_text.lower())
        if token
    }
    if not query_tokens:
        return False

    scope_keywords = build_scope_keywords(archive_dir)
    overlap = query_tokens.intersection(scope_keywords)
    return len(overlap) > 0


# Function to query the index with text/vector input and return ranked retrieval details.
def query_custom_index(
    query_text: str | None = None,
    query_vector: list[float] | None = None,
    top_k: int = 8,
    index_dir: Path = DEFAULT_INDEX_DIR,
) -> str:
    """Retrieve best document and best chunk using similarity/vector search.

    Requirements covered:
    - Accepts query string, embedding vector, or both.
    - Retrieves best document and best chunk from that document.
    - Uses vector similarity retrieval.
    - Returns out-of-scope message before searching if query text is unrelated.
    """
    if query_text is None and query_vector is None:
        raise ValueError("Provide query_text, query_vector, or both.")

    # Out-of-scope guard (exercise requirement): skip retrieval if query is unrelated.
    if query_text is not None and not is_query_in_scope(query_text):
        return (
            "I am sorry, that question seems out of scope for this knowledge base. "
            "Please ask about Cleaning, Metal Music, Pets, Transformers, or World Cup topics."
        )

    vector_store = load_chroma_index(index_dir)

    # Search path 1: text query with distance scores (smaller distance = better match).
    if query_text is not None:
        raw_results = vector_store.similarity_search_with_score(query_text, k=top_k)
    else:
        # Search path 2: vector-only query (no out-of-scope lexical check possible here).
        raw_docs = vector_store.similarity_search_by_vector(query_vector, k=top_k)
        raw_results = [(doc, None) for doc in raw_docs]

    if not raw_results:
        return "No relevant documents were found in the index."

    # Rank documents by best score, then by number of matched chunks.
    doc_ranking: dict[str, dict[str, object]] = {}
    for rank, (doc, distance) in enumerate(raw_results):
        document_name = str(doc.metadata.get("document_name", "unknown"))
        entry = doc_ranking.setdefault(
            document_name,
            {
                "best_distance": float("inf"),
                "hit_count": 0,
                "best_chunk": "",
                "author": doc.metadata.get("author", "Unknown"),
                "topic": doc.metadata.get("topic", "unknown"),
                "number_of_pages": doc.metadata.get("number_of_pages", "Unknown"),
                "first_rank": rank,
            },
        )

        entry["hit_count"] = int(entry["hit_count"]) + 1

        if distance is None:
            # For vector-only mode, keep first chunk as best chunk if no score is available.
            if not entry["best_chunk"]:
                entry["best_chunk"] = doc.page_content
        else:
            if float(distance) < float(entry["best_distance"]):
                entry["best_distance"] = float(distance)
                entry["best_chunk"] = doc.page_content

    # Pick best document: smallest distance first, then higher hit count.
    sorted_docs = sorted(
        doc_ranking.items(),
        key=lambda item: (
            item[1]["best_distance"] if item[1]["best_distance"] != float("inf") else 999999,
            -int(item[1]["hit_count"]),
            int(item[1]["first_rank"]),
        ),
    )
    best_document_name, best_info = sorted_docs[0]

    # Build a concise text response for Step 2 demonstrations.
    best_chunk_text = str(best_info["best_chunk"]).strip()
    if len(best_chunk_text) > 1200:
        best_chunk_text = best_chunk_text[:1200] + "..."

    supporting_docs = ", ".join(name for name, _ in sorted_docs[:3])
    return (
        f"Best document: {best_document_name}\n"
        f"Author: {best_info['author']}\n"
        f"Topic: {best_info['topic']}\n"
        f"Number of pages: {best_info['number_of_pages']}\n"
        f"Matched chunks in best doc: {best_info['hit_count']}\n"
        f"Supporting documents (top 3): {supporting_docs}\n\n"
        f"Best chunk:\n{best_chunk_text}"
    )


# =============================================================================
# STEP 3: Use retrieved context in a grounded prompt for LLM answers
# =============================================================================

# Function to load environment variables from a .env file in this folder.
def load_env_from_file(env_path: Path) -> None:
    """Load KEY=VALUE entries from .env into process environment."""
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


# Function to answer questions with Groq using only context retrieved from Step 2.
def answer_question_with_context(
    question: str,
    top_k: int = 8,
    index_dir: Path = DEFAULT_INDEX_DIR,
    model_name: str | None = None,
) -> str:
    """Run Step 3 grounded QA with strict context-only behavior."""
    # Step 3 requires context from Step 2 retrieval.
    retrieved_context = query_custom_index(
        query_text=question,
        top_k=top_k,
        index_dir=index_dir,
    )

    # If Step 2 says out-of-scope, return the same message directly.
    if retrieved_context.startswith("I am sorry, that question seems out of scope"):
        return retrieved_context

    if retrieved_context.startswith("No relevant documents were found"):
        return "I don't know, that is not part of my context"

    # Load .env and resolve Groq API key.
    load_env_from_file(Path(__file__).parent / ".env")
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        raise EnvironmentError(
            "GROQ_API_KEY environment variable is not set. "
            "Set it in a .env file or export it in your terminal session."
        )

    # Strict grounded prompt: answer only from provided retrieval context.
    prompt = ChatPromptTemplate.from_template(
        """You are a strict assistant.

Rules:
1) Answer ONLY using the provided context.
2) If context does not contain enough information, respond exactly: "I don't know, that is not part of my context".
3) Do not use external knowledge.
4) Keep the answer concise and factual.

Context:
{context}

Question:
{question}

Answer:"""
    )

    llm = ChatGroq(
        model=model_name or os.getenv("MODEL_NAME", "openai/gpt-oss-20b"),
        api_key=groq_api_key,
        temperature=0,
    )

    chain = prompt | llm
    response = chain.invoke({"context": retrieved_context, "question": question})
    return str(response.content)


if __name__ == "__main__":
    main()
