"""
Tiny dev-only reverse proxy. Zero dependencies — just Python's standard library.

    python3 dev-proxy.py

Serves index.html at / and proxies everything else to IMMICH_UPSTREAM with
permissive CORS headers added. Reads .env from the script directory; the
served HTML is augmented with a <script>window.__IMMICH_CONFIG__</script>
tag carrying IMMICH_UPSTREAM/IMMICH_SHARE_KEY so the SPA boots without
needing URL params. For local development only — in production, host
index.html same-origin with Immich (or add CORS at your reverse proxy).
"""
import http.server
import socketserver
import urllib.request
import urllib.error
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                if (v.startswith('"') and v.endswith('"')) or \
                   (v.startswith("'") and v.endswith("'")):
                    v = v[1:-1]
                os.environ.setdefault(k, v)
    except FileNotFoundError:
        pass


load_dotenv(os.path.join(ROOT, ".env"))

UPSTREAM = (os.environ.get("IMMICH_UPSTREAM") or os.environ.get("UPSTREAM") or "").rstrip("/")
SHARE_KEY = os.environ.get("IMMICH_SHARE_KEY", "")
PORT = int(os.environ.get("PORT", "8766"))
HOST = os.environ.get("HOST", "127.0.0.1")

if not UPSTREAM:
    sys.stderr.write(
        "dev-proxy: IMMICH_UPSTREAM is not set.\n"
        "Create a .env file (see .env.example) or export IMMICH_UPSTREAM.\n"
    )
    sys.exit(1)


def config_script():
    cfg = json.dumps({"base": "", "key": SHARE_KEY})
    return ("<script>window.__IMMICH_CONFIG__ = %s;</script>" % cfg).encode("utf-8")


HOP_BY_HOP = {
    "host", "connection", "keep-alive", "proxy-authenticate",
    "proxy-authorization", "te", "trailers", "transfer-encoding",
    "upgrade", "origin", "referer", "content-length",
}


class Handler(http.server.BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS, POST, PUT, DELETE")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Range")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            self._serve_index()
            return
        self._proxy()

    def do_HEAD(self): self._proxy()
    def do_POST(self): self._proxy()
    def do_PUT(self): self._proxy()
    def do_DELETE(self): self._proxy()

    def _serve_index(self):
        file_path = os.path.join(ROOT, "index.html")
        try:
            with open(file_path, "rb") as f:
                html = f.read()
        except FileNotFoundError:
            self.send_response(404)
            self._cors()
            self.end_headers()
            return
        html = html.replace(b"</head>", config_script() + b"</head>", 1)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(html)

    def _proxy(self):
        url = UPSTREAM + self.path
        body = None
        clen = self.headers.get("Content-Length")
        if clen and clen.isdigit() and int(clen) > 0:
            body = self.rfile.read(int(clen))

        req = urllib.request.Request(url, data=body, method=self.command)
        for k, v in self.headers.items():
            if k.lower() in HOP_BY_HOP:
                continue
            req.add_header(k, v)

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                self.send_response(resp.status)
                for k, v in resp.headers.items():
                    if k.lower() in ("transfer-encoding", "content-encoding", "connection"):
                        continue
                    self.send_header(k, v)
                self._cors()
                self.end_headers()
                if self.command != "HEAD":
                    while True:
                        chunk = resp.read(64 * 1024)
                        if not chunk:
                            break
                        try:
                            self.wfile.write(chunk)
                        except (BrokenPipeError, ConnectionResetError):
                            break
        except urllib.error.HTTPError as e:
            self.send_response(e.code)
            for k, v in e.headers.items():
                if k.lower() in ("transfer-encoding", "content-encoding", "connection"):
                    continue
                self.send_header(k, v)
            self._cors()
            self.end_headers()
            try:
                self.wfile.write(e.read())
            except Exception:
                pass
        except Exception as e:
            self.send_response(502)
            self._cors()
            self.end_headers()
            self.wfile.write(("Upstream error: %s" % e).encode())

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))


class ReusableServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with ReusableServer((HOST, PORT), Handler) as httpd:
        print("Dev proxy on http://%s:%d (upstream %s)" % (HOST, PORT, UPSTREAM))
        print("Share key: %s" % ("(set, injected into HTML)" if SHARE_KEY else "(not set — pass ?key= or #<key>)"))
        httpd.serve_forever()
