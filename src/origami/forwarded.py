"""Show what reading the first or the last X-Forwarded-For entry does, with a local proxy that adds what it saw.

One client sends many requests and writes a random address in the header each time. This shows that the mechanism
works in general. It does not show what Hugging Face did.

Run with: uv run --locked python -m origami.forwarded
"""

import json
import random
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def first(header: str) -> str:
    """What the dataset's public code keeps."""
    return header.split(",")[0].strip()


def trusted(header: str, proxies: int = 1) -> str:
    """The entry written by the outermost of our own proxies. Nothing to its left can be trusted."""
    entries = [entry.strip() for entry in header.split(",")]
    return entries[-proxies]


class Quiet(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def answer(self, body: bytes) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)


class App(Quiet):
    def do_GET(self) -> None:
        self.answer(self.headers["X-Forwarded-For"].encode())


def simulate(requests: int = 1000, seed: int = 0) -> dict[str, int]:
    """Distinct "users" that one client looks like, by each reading of the header."""
    app = ThreadingHTTPServer(("127.0.0.1", 0), App)

    class Proxy(Quiet):
        def do_GET(self) -> None:
            sent, seen = self.headers.get("X-Forwarded-For"), self.client_address[0]
            onward = urllib.request.Request(
                f"http://127.0.0.1:{app.server_port}", headers={"X-Forwarded-For": f"{sent}, {seen}" if sent else seen}
            )
            with urllib.request.urlopen(onward) as response:
                self.answer(response.read())

    proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
    for server in (app, proxy):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    rng, by_first, by_trusted = random.Random(seed), set(), set()
    try:
        for _ in range(requests):
            made_up = ".".join(str(rng.randrange(256)) for _ in range(4))
            request = urllib.request.Request(
                f"http://127.0.0.1:{proxy.server_port}", headers={"X-Forwarded-For": made_up}
            )
            with urllib.request.urlopen(request) as response:
                header = response.read().decode()
            by_first.add(first(header))
            by_trusted.add(trusted(header))
    finally:
        for server in (proxy, app):
            server.shutdown()
            server.server_close()
    return {"requests": requests, "first_entry": len(by_first), "trusted_entry": len(by_trusted)}


if __name__ == "__main__":
    print(json.dumps(simulate(), indent=2))
