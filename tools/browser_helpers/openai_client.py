import os
from pathlib import Path

from openai import OpenAI


def _load_api_key() -> str:
    env_key = os.getenv("OPENAI_API_KEY")
    if env_key:
        return env_key

    key_path = Path("gpt.key")
    if not key_path.exists():
        raise FileNotFoundError("Missing gpt.key file with your API key.")
    key = key_path.read_text().strip()
    if not key:
        raise ValueError("gpt.key is empty.")
    return key


def get_openai_client() -> OpenAI:
    """Return an OpenAI client using env var or gpt.key fallback."""
    return OpenAI(api_key=_load_api_key())

