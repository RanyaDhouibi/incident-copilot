"""A tiny stand-in for an OpenAI-compatible server, used by the smoke test only.

It always gives the same answer. It tests the wiring around a model, not a model.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ANSWER = "Check the recent deploy and the database connection pool first [1]."


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if self.path != "/v1/chat/completions" or not self.headers.get("Authorization"):
            self.send_error(400)
            return
        body = json.dumps(
            {
                "choices": [{"message": {"content": ANSWER}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            }
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 9000), Handler).serve_forever()
