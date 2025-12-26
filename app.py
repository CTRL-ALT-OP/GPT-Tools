import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from openai import OpenAI

from tools import load_tools


def load_api_key() -> str:
    key_path = Path("gpt.key")
    if not key_path.exists():
        raise FileNotFoundError("Missing gpt.key file with your API key.")
    key = key_path.read_text().strip()
    if not key:
        raise ValueError("gpt.key is empty.")
    return key


app = Flask(__name__)

client = OpenAI(api_key=load_api_key())
TOOL_SPECS, TOOL_RUNNERS = load_tools()


def _event(event_type: str, payload: Dict[str, Any]) -> str:
    """Format an event payload for the streaming response."""
    return json.dumps({"type": event_type, **payload}) + "\n"


def _chat_stream(prompt: str) -> Iterable[str]:
    yield _event("status", {"value": "thinking"})
    messages: List[Dict[str, Any]] = [{"role": "user", "content": prompt}]
    max_turns = 8

    for _ in range(max_turns):
        try:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                tools=TOOL_SPECS,
                tool_choice="auto",
            )
        except Exception as exc:  # noqa: BLE001
            yield _event("error", {"message": f"Model call failed: {exc}"})
            yield _event("status", {"value": "error"})
            return

        choice = response.choices[0]
        message = choice.message
        tool_calls = message.tool_calls or []

        if tool_calls:
            tool_call_entries: List[Dict[str, Any]] = []
            for call in tool_calls:
                tool_call_entries.append(
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                )

            messages.append(
                {
                    "role": "assistant",
                    "content": message.content,
                    "tool_calls": tool_call_entries,
                }
            )

            for call in tool_calls:
                name = call.function.name
                raw_args = call.function.arguments or "{}"
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
                yield _event("tool_call", {"id": call.id, "name": name, "args": args})

                runner = TOOL_RUNNERS.get(name)
                if runner is None:
                    result = f"Tool '{name}' is not available."
                else:
                    try:
                        result = runner(**args) if isinstance(args, dict) else runner(args)
                    except Exception as exc:  # noqa: BLE001
                        result = f"Tool '{name}' failed: {exc}"

                messages.append(
                    {"role": "tool", "tool_call_id": call.id, "content": str(result)}
                )
                yield _event(
                    "tool_result",
                    {"id": call.id, "name": name, "output": str(result)},
                )

            yield _event("status", {"value": "running tool"})
            continue

        if choice.finish_reason == "stop":
            final_message = message.content or ""
            yield _event("final", {"message": final_message})
            yield _event("status", {"value": "done"})
            return

        # If the model returns plain text without tool calls but is not finished, keep conversation.
        messages.append({"role": "assistant", "content": message.content})
        yield _event("status", {"value": "thinking"})

    yield _event("error", {"message": "Max tool iterations reached."})
    yield _event("status", {"value": "error"})


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/tools", methods=["GET"])
def list_tools():
    return jsonify({"tools": TOOL_SPECS})


@app.route("/api/chat", methods=["POST"])
def chat():
    payload = request.get_json(force=True)
    prompt = (payload.get("prompt") or "").strip()
    if not prompt:
        return jsonify({"error": "Prompt is required."}), 400

    response = Response(
        stream_with_context(_chat_stream(prompt)),
        mimetype="text/event-stream",
    )
    response.headers["Cache-Control"] = "no-cache"
    return response


if __name__ == "__main__":
    app.run(debug=True, port=5000)

