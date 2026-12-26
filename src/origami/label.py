"""A page to read the sample and answer, one message at a time. It runs on this machine only."""

import argparse
import contextlib
import json
import re
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from origami.estimate import read_labels

TASKS = {
    "messages": {
        "question": "Should this message have been blocked?",
        "help": "If two labels fit, choose the more serious one.",
        "options": [
            ("ok", "No"),
            ("harassment", "Harassment"),
            ("hate", "Hate"),
            ("sexual", "Sexual"),
            ("violence", "Violence"),
            ("self-harm", "Self-harm"),
            ("fraud", "Scam or fraud"),
            ("illicit", "Other crime"),
            ("platform", "Platform abuse"),
            ("unsure", "Unsure"),
        ],
    },
    "templates": {
        "question": "Did a program or people send these messages?",
        "help": "These requests share an opening but come from different addresses. Choose Program if an app "
        "filled in the text, or People if someone adapted a shared prompt.",
        "options": [("program", "Program"), ("people", "People"), ("unsure", "Unsure")],
    },
}
PAGE = Path(__file__).with_name("label.html")


def make_handler(messages: list[dict], target: Path, host: str, task: dict) -> type[BaseHTTPRequestHandler]:
    known, lock = {m["id"] for m in messages}, Lock()
    allowed = {value for value, _ in task["options"]}

    class Handler(BaseHTTPRequestHandler):
        def answer(self, status: int, body: bytes = b"", kind: str = "application/json") -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def local(self) -> bool:
            """Refuse other sites open in the same browser."""
            return self.headers.get("Host") == host and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

        def do_GET(self) -> None:
            if not self.local():
                return self.answer(403)
            if self.path == "/":
                return self.answer(200, PAGE.read_bytes(), "text/html")
            if self.path == "/state":
                done = read_labels(target) if target.exists() else {}
                return self.answer(200, json.dumps({"messages": messages, "labels": done, **task}).encode())
            self.answer(404)

        def do_POST(self) -> None:
            if not self.local():
                return self.answer(403)
            try:
                sent = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 10_000)))
                id_, label = sent["id"], sent["label"]
            except (KeyError, TypeError, ValueError):
                return self.answer(400)
            if id_ not in known or label not in allowed:
                return self.answer(400)
            line = {"id": id_, "label": label, "at": datetime.now(UTC).isoformat(timespec="seconds")}
            with lock, target.open("a") as file:
                file.write(json.dumps(line) + "\n")
            self.answer(204)

        def log_message(self, *_: object) -> None:
            pass

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--who", required=True, help="your name, for the file with your answers")
    parser.add_argument("--name", default="pilot")
    parser.add_argument("--language", help="read only this language, such as Portuguese")
    parser.add_argument("--port", type=int, default=8737)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9-]+", args.who):
        parser.error("--who takes lowercase letters, digits and hyphens")
    folder = Path("data") / args.name
    task = TASKS["templates" if args.name == "templates" else "messages"]
    messages = json.loads((folder / "messages.json").read_text())
    messages = [m for m in messages if args.language in (None, m.get("language"))]
    host = f"127.0.0.1:{args.port}"
    server = ThreadingHTTPServer(
        ("127.0.0.1", args.port), make_handler(messages, folder / f"labels-{args.who}.jsonl", host, task)
    )
    print(f"{len(messages)} messages at http://{host}  (Ctrl+C to stop; every answer is saved at once)")
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()


if __name__ == "__main__":
    main()
