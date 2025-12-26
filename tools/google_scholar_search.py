import json
from typing import List

from tools.browser_helpers import perform_scholar_search

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "google_scholar_search",
        "description": "Advanced web search that supports search patterns on Google Scholar for scholarly articles.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Scholarly search query to run on Google Scholar.",
                },
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 20,
                    "description": "Optional cap on number of results to return (default 10).",
                },
            },
            "required": ["query"],
        },
    },
}


def run(query: str, max_results: int | None = None) -> str:
    """
    Execute a Google Scholar search and return a JSON list of results.

    Each result contains url, title, and snippet.
    """
    results: List[dict] = perform_scholar_search(query)
    limit = max_results or 10
    trimmed = results[:limit]
    return json.dumps(trimmed, ensure_ascii=False)

