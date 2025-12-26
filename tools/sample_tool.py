"""Example tool demonstrating expected shape."""

TOOL_SPEC = {
    "type": "function",
    "function": {
        "name": "echo_tool",
        "description": "Echo back the provided text.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "The text to echo back.",
                }
            },
            "required": ["text"],
        },
    },
}


def run(text: str) -> str:
    """Return the text back to the model."""
    return text

