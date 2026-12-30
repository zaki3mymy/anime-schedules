import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest


@dataclass
class ReceivedRequest:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes


@dataclass
class StubApi:
    """Annict と通知 API の代わりに、localhost で応答するサーバー。"""

    url: str
    status: int = 200
    body: bytes = b"{}"
    requests: list[ReceivedRequest] = field(default_factory=list)


@pytest.fixture
def stub_api():
    class Handler(BaseHTTPRequestHandler):
        def _respond(self):
            length = int(self.headers.get("Content-Length", 0))
            stub.requests.append(
                ReceivedRequest(
                    method=self.command,
                    path=self.path,
                    headers={k.lower(): v for k, v in self.headers.items()},
                    body=self.rfile.read(length),
                )
            )
            self.send_response(stub.status)
            self.send_header("Content-Length", str(len(stub.body)))
            self.end_headers()
            self.wfile.write(stub.body)

        do_GET = do_POST = _respond

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    stub = StubApi(url=f"http://127.0.0.1:{server.server_port}")
    # poll_interval は shutdown を待つ時間になる。既定の 0.5 秒だと、テストごとに最大 0.5 秒かかる
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}
    )
    thread.start()
    yield stub
    server.shutdown()
    thread.join()
    server.server_close()
