"""Console de l'agent. Écoute IPv4 locale uniquement, jeton par session."""
import hmac
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from .config import require


def ui(name):
    return files("vigie").joinpath("ui").joinpath(name).read_text(encoding="utf-8")


def report(data):
    raw = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
    return (ui("index.html")
        .replace('<link rel="stylesheet" href="/app.css">', '<style>'+ui("app.css")+'</style>')
        .replace('<script src="/app.js" defer></script>', '')
        .replace('</body>', '<script type="application/json" id="snapshot">'+raw+
                 '</script><script>'+ui("app.js")+'</script></body>'))


def server(engine, port=0):
    token = secrets.token_urlsafe(32)
    static = {"/":("text/html", ui("index.html").encode()),
              "/app.js":("application/javascript", ui("app.js").encode()),
              "/app.css":("text/css", ui("app.css").encode())}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(8)

        def reply(self, body, status=200, typ="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", typ+"; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                             "style-src 'self' 'unsafe-inline'; img-src data:; connect-src 'self'; "
                             "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def allowed(self):
            origin = self.headers.get("Origin", "http://"+host)
            return self.headers.get("Host") == host and origin == "http://"+host

        def auth(self):
            return self.allowed() and hmac.compare_digest(self.headers.get(
                "Authorization", "").encode(), ("Bearer "+token).encode())

        def do_GET(self):
            if self.allowed() and self.path in static:
                mime, body = static[self.path]
                return self.reply(body, typ=mime)
            if not self.auth():
                return self.reply({"error":"Lien de session invalide."}, 403)
            if self.path == "/state":
                return self.reply(engine.state())
            if self.path == "/report":
                return self.reply(report(engine.state()).encode(), typ="text/html")
            return self.reply({}, 404)

        def do_POST(self):
            if not self.auth() or self.path != "/action":
                return self.reply({"error":"Action refusée."}, 403)
            try:
                n = int(self.headers.get("Content-Length","0"))
                require(0 < n <= 1024 and self.headers.get_content_type() == "application/json",
                        "Requête invalide.")
                body = json.loads(self.rfile.read(n))
                require(isinstance(body, dict) and isinstance(body.get("action"),str), "Action invalide.")
                engine.action(body["action"], body.get("id"))
            except (ValueError, OSError) as exc:
                return self.reply({"error":str(exc)}, 409)
            return self.reply({"ok":True})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    host = "127.0.0.1:"+str(httpd.server_port)
    return httpd, "http://"+host+"/#"+token
