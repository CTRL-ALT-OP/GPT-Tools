import json
from pathlib import Path
from typing import Dict

from tools.browser_helpers import get_openai_client, save_page_as_pdf

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "fetch_url_to_pdf",
        "description": (
            "Open a URL in a headless Chrome browser. If it is a PDF link, "
            "return the link; otherwise render the page to PDF, upload it, "
            "and return the uploaded file reference."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The URL to open and convert/upload.",
                }
            },
            "required": ["url"],
        },
    },
}


def _build_response(file_payload: Dict[str, str]) -> str:
    return json.dumps(
        {"message": "Call successful. File uploaded.", "file": file_payload},
        ensure_ascii=False,
    )


def run(url: str) -> str:
    """
    Fetch a URL, returning an input_file reference.

    - If the URL is already a PDF, return the link directly.
    - Otherwise, render to PDF with headless Chrome, upload via OpenAI Files API,
      and return the uploaded file id.
    """
    lowered = url.lower()
    if lowered.endswith(".pdf"):
        return _build_response({"type": "input_file", "file_url": url})

    try:
        pdf_path = save_page_as_pdf(url)
        client = get_openai_client()
        with pdf_path.open("rb") as pdf_file:
            uploaded = client.files.create(
                file=pdf_file,
                purpose="assistants",
                expires_after={"anchor": "created_at", "seconds": 2592000},
            )
        return _build_response({"type": "input_file", "file_id": uploaded.id})
    except Exception as exc:  # noqa: BLE001
        return json.dumps(
            {"message": "Call failed.", "error": str(exc)},
            ensure_ascii=False,
        )

