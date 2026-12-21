"""Thin Ollama wrapper. Everything LLM-related goes through `complete`, so tests can mock it."""
from __future__ import annotations

import os

DEFAULT_MODEL = "qwen2.5:7b-instruct"


def model_name() -> str:
    """Model to use: OLLAMA_MODEL env var or the default."""
    return os.environ.get("OLLAMA_MODEL", DEFAULT_MODEL)


def complete(prompt: str, system: str | None = None, json_mode: bool = False,
             temperature: float = 0.0) -> str:
    """Send one prompt to the local Ollama model and return the text reply."""
    from langchain_ollama import ChatOllama  # imported lazily so tests need no server

    llm = ChatOllama(
        model=model_name(),
        temperature=temperature,
        format="json" if json_mode else None,
        base_url=os.environ.get("OLLAMA_HOST", "http://localhost:11434"),
    )
    messages = ([("system", system)] if system else []) + [("human", prompt)]
    return str(llm.invoke(messages).content)
