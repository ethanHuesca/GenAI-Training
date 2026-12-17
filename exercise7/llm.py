"""Shared helper: send one system prompt + user message to the Groq LLM."""
from __future__ import annotations

import os

from groq import Groq

from config import MODEL_NAME

_client: Groq | None = None


def ask_llm(system_prompt: str, user_message: str) -> str:
    """Return the model's text reply for a single prompt."""
    global _client
    if _client is None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise EnvironmentError("GROQ_API_KEY is not set. Add it to exercise7/.env.")
        _client = Groq(api_key=api_key)

    response = _client.chat.completions.create(
        model=MODEL_NAME,
        temperature=0,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    )
    return response.choices[0].message.content.strip()
