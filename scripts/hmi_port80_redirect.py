#!/usr/bin/env python3
"""Port 80 prijme požiadavku a prehliadač pošle na HMI na porte 8000."""

import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

_HOST = re.compile(r"^[A-Za-z0-9._-]+$")


def redirect_location(host_header, path):

    host = (host_header or "").strip()

    if host.startswith("[") and "]" in host:
        host = host[1:host.index("]")]
    else:
        host = host.split(":")[0]

    if _HOST.fullmatch(host) is None:
        host = "127.0.0.1"

    if path == "" or not path.startswith("/"):
        path = "/"

    return f"http://{host}:8000{path}"


class RedirectHandler(BaseHTTPRequestHandler):

    protocol_version = "HTTP/1.1"

    def do_GET(self):

        self._redirect()

    def do_HEAD(self):

        self._redirect()

    def _redirect(self):

        target = redirect_location(self.headers.get("Host"), self.path or "/")
        print(f"HMI-REDIRECT {self.client_address[0]} {self.command} {self.path} -> {target}", flush=True)
        body = b""
        self.send_response(302)
        self.send_header("Location", target)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, fmt, *args):

        return


def serve():

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer(("0.0.0.0", 80), RedirectHandler)
    print("HMI-REDIRECT poslucham na porte 80", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    try:
        serve()
    except OSError as error:
        print(f"HMI-REDIRECT port 80: {error}", file=sys.stderr, flush=True)
        raise SystemExit(1) from error
