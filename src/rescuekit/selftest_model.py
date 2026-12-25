# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""A pretend AI service for the self-test: it asks for one shell command, then says "done".

It lets the test run the real agents, with their real policy files, without an account.
"""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

_USAGE = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}


def _tool_names(request: dict[str, Any]) -> set[str]:
    tools = request.get("tools") or []
    return {str(t.get("name") or t.get("function", {}).get("name")) for t in tools}


def responses_events(request: dict[str, Any], command: str) -> list[dict[str, Any]]:
    """OpenAI's Responses protocol, which Codex uses."""
    answered = any(item.get("type") == "function_call_output" for item in request["input"])
    item: dict[str, Any] = {
        "type": "message",
        "id": "m",
        "role": "assistant",
        "content": [{"type": "output_text", "text": "done"}],
    }
    if not answered and "exec_command" in _tool_names(request):
        call = {"name": "exec_command", "arguments": json.dumps({"cmd": command})}
        item = {"type": "function_call", "id": "f", "call_id": "c", **call}
    usage = {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}
    return [
        {"type": "response.created", "response": {"id": "r"}},
        {"type": "response.output_item.done", "output_index": 0, "item": item},
        {"type": "response.completed", "response": {"id": "r", "usage": usage}},
    ]


def chat_events(request: dict[str, Any], command: str) -> list[dict[str, Any]]:
    """The Chat Completions protocol, which OpenCode uses for a local model."""
    answered = any(message["role"] == "tool" for message in request["messages"])
    delta: dict[str, Any] = {"role": "assistant", "content": "done"}
    reason = "stop"
    if not answered and "shell" in _tool_names(request):
        arguments = json.dumps({"command": command, "description": "test"})
        call = {"index": 0, "id": "c", "type": "function"}
        delta = {
            "role": "assistant",
            "tool_calls": [{**call, "function": {"name": "shell", "arguments": arguments}}],
        }
        reason = "tool_calls"
    base = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "test"}
    return [
        {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
        {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": reason}], "usage": _USAGE},
    ]


@contextmanager
def fake_model(command: str) -> Iterator[str]:
    """Serve on localhost and yield the base URL."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path.endswith("/responses"):
                events = responses_events(request, command)
                lines = [f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events]
            else:
                lines = [f"data: {json.dumps(e)}\n\n" for e in chat_events(request, command)]
                lines.append("data: [DONE]\n\n")
            body = "".join(lines).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1"
    finally:
        server.shutdown()
        server.server_close()
