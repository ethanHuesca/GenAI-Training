"""Exercise 7 HTTP API for chat turns, human review, and thread state."""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import RLock
from urllib.parse import unquote, urlsplit

from database import create_database
from workflow import build_workflow, invoke_with_memory, resume_with_memory


MAX_REQUEST_BYTES = 1_000_000


def _pending_interrupt(snapshot) -> dict[str, object] | None:
    """Return the first serializable LangGraph interrupt, if this thread is paused."""
    for task in getattr(snapshot, "tasks", ()):
        for pending in getattr(task, "interrupts", ()) or ():
            value = getattr(pending, "value", None)
            if isinstance(value, dict):
                return value
    return None


def _serialize_message(message) -> dict[str, object]:
    """Convert a LangChain message into a small JSON-friendly chat item."""
    message_type = getattr(message, "type", "assistant")
    role = "user" if message_type == "human" else "assistant"
    content = getattr(message, "content", str(message))
    return {"role": role, "content": content}


def create_server(graph=None, host: str = "127.0.0.1", port: int = 8000) -> ThreadingHTTPServer:
    """Create a local API server around one checkpointed Exercise 7 graph."""
    if graph is None:
        create_database()
        graph = build_workflow()
    graph_lock = RLock()

    class RequestHandler(BaseHTTPRequestHandler):
        server_version = "Exercise7API/1.0"

        def log_message(self, format_string: str, *args) -> None:
            print(f"[Exercise 7 API] {format_string % args}")

        def _send_json(self, status_code: int, body: dict[str, object]) -> None:
            encoded = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(encoded)

        def _read_json(self) -> dict[str, object] | None:
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length."})
                return None
            if size < 0 or size > MAX_REQUEST_BYTES:
                self._send_json(413, {"error": "Request body is too large."})
                return None
            try:
                value = json.loads(self.rfile.read(size).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"error": "Request body must be valid JSON."})
                return None
            if not isinstance(value, dict):
                self._send_json(400, {"error": "Request body must be a JSON object."})
                return None
            return value

        def _valid_thread_id(self, value: object) -> str | None:
            if not isinstance(value, str) or not value.strip() or len(value) > 200:
                self._send_json(400, {"error": "thread_id must be a non-empty string of at most 200 characters."})
                return None
            return value.strip()

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            body = self._read_json()
            if body is None:
                return
            thread_id = self._valid_thread_id(body.get("thread_id"))
            if thread_id is None:
                return

            try:
                if path == "/chat":
                    message = body.get("message")
                    if not isinstance(message, str) or not message.strip():
                        self._send_json(400, {"error": "message must be a non-empty string."})
                        return
                    with graph_lock:
                        result = invoke_with_memory(graph, message, thread_id)
                elif path == "/resume":
                    decision = body.get("decision")
                    payload = body.get("payload", {})
                    if not isinstance(decision, str) or not decision.strip():
                        self._send_json(400, {"error": "decision must be a non-empty string."})
                        return
                    if not isinstance(payload, dict):
                        self._send_json(400, {"error": "payload must be a JSON object."})
                        return
                    resume_value = {**payload, "decision": decision.strip().lower()}
                    with graph_lock:
                        result = resume_with_memory(graph, thread_id, resume_value)
                else:
                    self._send_json(404, {"error": "Endpoint not found."})
                    return
            except (ValueError, KeyError) as error:
                self._send_json(400, {"error": str(error)})
                return
            except Exception as error:
                self._send_json(500, {"error": f"Workflow failed: {type(error).__name__}: {error}"})
                return

            if result.get("status") == "interrupted":
                self._send_json(200, {
                    "status": "interrupted",
                    "thread_id": thread_id,
                    "interrupt": result.get("interrupt", {}),
                })
            else:
                self._send_json(200, {
                    "status": "completed",
                    "thread_id": thread_id,
                    "final_response": result.get("final_response", ""),
                })

        def do_GET(self) -> None:
            prefix = "/state/"
            path = urlsplit(self.path).path
            if not path.startswith(prefix):
                self._send_json(404, {"error": "Endpoint not found."})
                return
            thread_id = self._valid_thread_id(unquote(path[len(prefix):]))
            if thread_id is None:
                return
            config = {"configurable": {"thread_id": thread_id}}
            try:
                with graph_lock:
                    snapshot = graph.get_state(config)
            except Exception as error:
                self._send_json(500, {"error": f"Could not read thread state: {type(error).__name__}: {error}"})
                return

            values = getattr(snapshot, "values", {}) or {}
            history = [_serialize_message(message) for message in values.get("messages", [])]
            interrupt_payload = _pending_interrupt(snapshot)
            response: dict[str, object] = {
                "thread_id": thread_id,
                "history": history,
                "pending_interrupt": interrupt_payload,
            }
            if interrupt_payload:
                response["status"] = "interrupted"
            elif history:
                response["status"] = "completed"
            else:
                response["status"] = "empty"
            self._send_json(200, response)

    return ThreadingHTTPServer((host, port), RequestHandler)


def main() -> None:
    """Run the Exercise 7 API on the local machine."""
    server = create_server()
    print(f"Exercise 7 API listening at http://{server.server_address[0]}:{server.server_address[1]}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping Exercise 7 API.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
