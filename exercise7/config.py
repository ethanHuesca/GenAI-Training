"""Shared configuration: paths, environment variables, and model settings."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
DATABASE_PATH = BASE_DIR / "exercise7.db"
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH)
load_dotenv(dotenv_path=BASE_DIR.parent / "exercise2" / ".env")
MODEL_NAME = os.getenv("MODEL_NAME", "openai/gpt-oss-20b")

# Challenge 1: reuse the vector index already built in exercise 3.
RAG_INDEX_DIR = BASE_DIR.parent / "exercise3" / "index_chroma"
RAG_COLLECTION_NAME = "synthetic_knowledge_items"
