"""仅在本机显示已采集的行情。运行本文件不会触发采集。"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
from urllib.parse import urlsplit

from collect import DEFAULT_OUTPUT, PROJECT, _output

STATIC = {"/": ("index.html","text/html"), "/index.html": ("index.html","text/html"),
          "/app.js": ("app.js","text/javascript"), "/style.css": ("style.css","text/css")}


def resource(root, path):
    """用固定文件表分隔演示和本机数据。"""
    if path == "/mode.js":
        return "text/javascript", b"window.PRIVATE_LOCAL = true;"
    if path in STATIC:
        name, mime = STATIC[path]
        return mime, (PROJECT / "docs" / name).read_bytes()
    if re.fullmatch(r"/data/(?:index|latest|history/\d{4}-\d\d-\d\d)\.json", path):
        file = _output(root) / path[6:]
        if file.is_file() and not file.is_symlink():
            return "application/json", file.read_bytes()
    raise FileNotFoundError


class Viewer(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{self.server.server_port}",
                                            f"localhost:{self.server.server_port}"):
            self.send_error(403)
            return
        try:
            mime, body = resource(self.server.root, urlsplit(self.path).path)
        except (OSError, ValueError):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="与 collect.py 使用同一数据目录")
    p.add_argument("--port", type=int, default=8756)
    args = p.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Viewer) as server:
        server.root = _output(args.output)
        print(f"本机复盘看板 http://127.0.0.1:{server.server_port}/   Ctrl+C 退出", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
