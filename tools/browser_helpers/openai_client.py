import os
from pathlib import Path

from openai import OpenAI


def _load_api_key() -> str:
    if env_key := os.getenv("OPENAI_API_KEY"):
        return env_key

    key_path = Path("gpt.key")
    if not key_path.exists():
        raise FileNotFoundError("Missing gpt.key file with your API key.")
    if key := key_path.read_text().strip():
        return key
    else:
        raise ValueError("gpt.key is empty.")


def get_openai_client() -> OpenAI:
    """Return an OpenAI client using env var or gpt.key fallback."""
    return OpenAI(api_key=_load_api_key())
