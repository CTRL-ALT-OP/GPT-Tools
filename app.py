import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    stream_with_context,
)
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


DEFAULT_TOOLS = [
    {"type": "code_interpreter", "container": {"type": "auto", "memory_limit": "4g"}},
    {"type": "web_search"},
]


def _event(event_type: str, payload: Dict[str, Any]) -> str:
    """Format an event payload for the streaming response."""
    return json.dumps({"type": event_type, **payload}) + "\n"


def _parse_output(
    output_items: List[Dict[str, Any]],
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Extract text chunks and tool calls from a Responses API payload."""
    text_parts: List[str] = []
    tool_calls: List[Dict[str, Any]] = []

    for item in output_items:
        item_type = item.get("type")
        if item_type in {"output_text", "text"}:
            text_parts.append(item.get("text") or "")
        elif item_type in {
            "output_tool_calls",
            "output_tool_call",
            "tool_calls",
            "function_call",
            "tool_call",
        }:
            calls = item.get("tool_calls") or item.get("calls") or [item]
            tool_calls.extend(calls)
        elif item_type == "message":
            # Responses API may wrap content inside message parts.
            for part in item.get("content") or []:
                ptype = part.get("type")
                if ptype in {"output_text", "text"}:
                    text_parts.append(part.get("text") or "")
                elif ptype in {
                    "output_tool_calls",
                    "tool_calls",
                    "function_call",
                    "tool_call",
                }:
                    calls = part.get("tool_calls") or part.get("calls") or [part]
                    tool_calls.extend(calls)
        elif "content" in item:
            # Fallback: look for content array directly.
            for part in item.get("content") or []:
                ptype = part.get("type")
                if ptype in {"output_text", "text"}:
                    text_parts.append(part.get("text") or "")
                elif ptype in {
                    "output_tool_calls",
                    "tool_calls",
                    "function_call",
                    "tool_call",
                }:
                    calls = part.get("tool_calls") or part.get("calls") or [part]
                    tool_calls.extend(calls)

    return text_parts, tool_calls


def _coerce_output_items(response) -> List[Dict[str, Any]]:
    """
    Normalize response.output to a list of dictionaries regardless of SDK object types.
    """
    items = getattr(response, "output", None) or []
    normalized: List[Dict[str, Any]] = []
    for item in items:
        if hasattr(item, "model_dump"):
            normalized.append(item.model_dump())
        elif isinstance(item, dict):
            normalized.append(item)
        else:
            # Fallback: best-effort conversion.
            normalized.append(json.loads(json.dumps(item, default=str)))
    return normalized


def _build_response_request(
    model: str,
    reasoning_effort: str | None,
    tools_payload: List[Dict[str, Any]],
    input_messages: List[Any],
) -> Dict[str, Any]:
    def _normalize_tools(tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        normalized: List[Dict[str, Any]] = []
        for tool in tools:
            ttype = tool.get("type")
            if ttype == "function":
                func = tool.get("function") or {}
                normalized.append(
                    {
                        "type": "function",
                        "name": func.get("name"),
                        "description": func.get("description"),
                        "parameters": func.get("parameters"),
                    }
                )
            else:
                # code_interpreter and web_search keep their shape
                normalized.append(tool)
        return normalized

    request_kwargs: Dict[str, Any] = {
        "model": model,
        "tools": _normalize_tools(tools_payload),
        "input": input_messages,
        "tool_choice": "auto",
    }

    if reasoning_effort:
        # Responses API expects a nested reasoning payload.
        request_kwargs["reasoning"] = {"effort": reasoning_effort}

    return request_kwargs


def _chat_stream(
    prompt: str,
    model: str,
    reasoning_effort: str | None,
    use_default_tools: bool,
) -> Iterable[str]:
    yield _event("status", {"value": "thinking"})
    max_turns = 8

    tools_payload: List[Dict[str, Any]] = list(TOOL_SPECS)
    if use_default_tools:
        tools_payload = tools_payload + DEFAULT_TOOLS

    # Responses API expects a list of structured input items.
    input_messages: List[Any] = [{"type": "message", "role": "user", "content": prompt}]

    for turn in range(max_turns):
        request_kwargs = _build_response_request(
            model=model,
            reasoning_effort=reasoning_effort,
            tools_payload=tools_payload,
            input_messages=input_messages,
        )

        try:
            response = client.responses.create(**request_kwargs)
        except Exception as exc:  # noqa: BLE001
            yield _event("error", {"message": f"Model call failed: {exc}"})
            yield _event("status", {"value": "error"})
            return

        payload = response.model_dump()
        output_items = _coerce_output_items(response)
        text_parts, tool_calls = _parse_output(output_items)

        if not output_items:
            yield _event("error", {"message": "No output returned from model."})
            yield _event("status", {"value": "error"})
            return

        if tool_calls:
            for call in tool_calls:
                # Responses API tool calls can be shaped either as function_call
                # items or tool_call collections.
                func = call.get("function") or {}
                name = func.get("name") or call.get("name") or "unknown"
                raw_args = func.get("arguments") or call.get("arguments") or "{}"
                # Prefer call_id (call_x) over id (fc_x) to satisfy Responses API.
                call_id = call.get("call_id") or call.get("id") or ""

                try:
                    args = (
                        json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    )
                except json.JSONDecodeError:
                    args = {}
                yield _event("tool_call", {"id": call_id, "name": name, "args": args})

                # Include the function call itself in the next input so the API
                # can pair the output with the correct call_id.
                call_payload = {
                    "type": "function_call",
                    "name": name,
                    "arguments": (
                        raw_args if isinstance(raw_args, str) else json.dumps(raw_args)
                    ),
                    "call_id": call_id,
                }
                input_messages.append(call_payload)

                runner = TOOL_RUNNERS.get(name)
                if runner is None:
                    result = f"Tool '{name}' is not available."
                else:
                    try:
                        result = (
                            runner(**args) if isinstance(args, dict) else runner(args)
                        )
                    except Exception as exc:  # noqa: BLE001
                        result = f"Tool '{name}' failed: {exc}"

                input_messages.append(
                    {
                        "type": "function_call_output",
                        "call_id": call_id,
                        "output": str(result),
                    }
                )
                yield _event(
                    "tool_result",
                    {"id": call_id, "name": name, "output": str(result)},
                )

            yield _event("status", {"value": "running tool"})
            continue

        final_message = "".join(text_parts).strip()
        if final_message:
            yield _event("final", {"message": final_message})
            yield _event("status", {"value": "done"})
            return
        else:
            yield _event("error", {"message": "Model returned no text."})
            yield _event("status", {"value": "error"})
            return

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
    model = (payload.get("model") or "gpt-5.2").strip()
    reasoning_effort = (payload.get("reasoning_effort") or "").strip() or None
    use_default_tools = bool(payload.get("use_default_tools"))

    if not prompt:
        return jsonify({"error": "Prompt is required."}), 400

    response = Response(
        stream_with_context(
            _chat_stream(
                prompt=prompt,
                model=model,
                reasoning_effort=reasoning_effort,
                use_default_tools=use_default_tools,
            )
        ),
        mimetype="text/event-stream",
    )
    response.headers["Cache-Control"] = "no-cache"
    return response


if __name__ == "__main__":
    app.run(debug=True, port=5000)
