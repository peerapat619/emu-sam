from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from urllib.parse import urlparse

from app.assistant import Assistant
from app.storage import Storage


ROOT = Path(__file__).parent


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


load_env_file(ROOT / ".env")
storage = Storage(str(ROOT / "assistant.db"))
assistant = Assistant(storage)


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send_file(ROOT / "static" / "index.html", "text/html; charset=utf-8")
            return
        if parsed.path == "/api/tasks":
            self._send_json({"tasks": storage.list_tasks()})
            return
        if parsed.path == "/api/status":
            free_status = assistant.free_status()
            self._send_json(
                {
                    "ai_configured": assistant.client.is_configured,
                    "provider": assistant.provider,
                    "model": assistant.model,
                    "free_model": assistant.free_model,
                    "free_ready": free_status.get("server_running") and free_status.get("model_available"),
                    "ollama": free_status,
                    "timezone": assistant.timezone,
                }
            )
            return
        if parsed.path.startswith("/static/"):
            super().do_GET()
            return
        self.send_error(404, "Not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/chat":
            self.send_error(404, "Not found")
            return

        length = int(self.headers.get("Content-Length", "0"))
        payload = self.rfile.read(length)
        try:
            data = json.loads(payload.decode("utf-8"))
            message = str(data.get("message", ""))
        except json.JSONDecodeError:
            self.send_error(400, "Invalid JSON")
            return

        self._send_json({"reply": assistant.handle(message)})

    def translate_path(self, path: str) -> str:
        static_root = ROOT
        parsed_path = urlparse(path).path.lstrip("/")
        return str(static_root / parsed_path)

    def _send_file(self, path: Path, content_type: str) -> None:
        data = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, data: dict) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def run() -> None:
    storage.init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 8000), Handler)
    print("Personal secretary chatbot running at http://127.0.0.1:8000")
    print(
        f"Provider: {assistant.provider} | OpenAI configured: {assistant.client.is_configured} | "
        f"OpenAI model: {assistant.model} | free model: {assistant.free_model} | timezone: {assistant.timezone}"
    )
    if not assistant.client.is_configured:
        print("Free mode uses Ollama if available. Set ASSISTANT_PROVIDER=openai only when you want OpenAI.")
    server.serve_forever()


if __name__ == "__main__":
    run()
