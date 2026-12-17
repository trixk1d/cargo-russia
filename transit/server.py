"""HTTP-слой. Статические файлы и JSON API находятся на одном адресе."""

import json
import re
import sqlite3
import traceback
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from . import accounts, database, deliveries, pricing
from .validation import Problem

WEB = Path(__file__).resolve().parents[1] / "web"
ASSETS = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}
ASSETS["/icons.svg"] = ("icons.svg", "image/svg+xml")
for filename in ("regular.woff", "bold.woff"):
    ASSETS["/" + filename] = (filename, "font/woff")
MAX_BODY = 256 * 1024


def endpoint(db, method, path, query, data, token):
    """Возвращает HTTP-код, результат и, при входе/выходе, новую cookie."""
    user = accounts.current_user(db, token)
    if method == "GET" and path == "/api/health":
        db.execute("SELECT COUNT(*) FROM orders")
        return 200, {"status": "ok", "database": "sqlite"}, None
    if method == "GET" and path == "/api/session":
        return 200, {"user": user, "demo": bool(accounts.demo_user(db))}, None
    if method == "POST" and path in ("/api/demo", "/api/login", "/api/register"):
        if path == "/api/demo":
            uid = accounts.demo_user(db)
            if uid is None:
                raise Problem(403, "В этой базе нет деморежима.")
        elif path == "/api/login":
            uid = accounts.login(db, data)
        else:
            uid = accounts.register(db, data)
        new_token = accounts.new_session(db, uid, token)
        return (
            (201 if path == "/api/register" else 200),
            {"user": accounts.current_user(db, new_token)},
            new_token,
        )
    if method == "POST" and path == "/api/logout":
        accounts.end_session(db, token)
        return 200, {"ok": True}, ""
    match = re.fullmatch(r"/api/track/([A-Fa-f0-9]{16})", path)
    if method == "GET" and match:
        return 200, deliveries.track(db, match[1]), None
    if not user:
        raise Problem(401, "Войдите в систему.")
    uid = user["id"]
    if path == "/api/quote" and method == "POST":
        return 200, pricing.calculate(data), None
    if path == "/api/orders":
        if method == "GET":
            return 200, deliveries.dashboard(db, query), None
        if method == "POST":
            return 201, deliveries.create(db, data, uid), None
    if path == "/api/export.csv" and method == "GET":
        return 200, deliveries.export_csv(db, query), None
    if path == "/api/vehicles":
        if method == "GET":
            return 200, {"vehicles": deliveries.fleet(db)}, None
        if method == "POST":
            return 201, deliveries.save_vehicle(db, data), None
    match = re.fullmatch(r"/api/vehicles/([0-9]{1,18})", path)
    if match:
        vid = int(match[1])
        if method == "PATCH":
            return 200, deliveries.save_vehicle(db, data, vid), None
        if method == "DELETE":
            return 200, deliveries.delete_vehicle(db, vid, data), None
    match = re.fullmatch(r"/api/orders/([0-9]{1,18})(/status|/comments)?", path)
    if match:
        oid, action = int(match[1]), match[2]
        if action == "/status" and method == "PATCH":
            return 200, deliveries.transition(db, oid, data, uid), None
        if action == "/comments" and method == "POST":
            return 201, deliveries.comment(db, oid, data, uid), None
        if action is None:
            if method == "GET":
                return 200, deliveries.details(db, oid), None
            if method == "PATCH":
                return 200, deliveries.update(db, oid, data, uid), None
            if method == "DELETE":
                return 200, deliveries.remove(db, oid, data), None
    raise Problem(404, "Маршрут не найден.")


class Handler(BaseHTTPRequestHandler):
    server_version = "Transit/1.0"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def send(self, code, payload, mime="application/json", cookie=None):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; object-src 'none'",
        )
        if mime == "text/csv":
            self.send_header("Content-Disposition", 'attachment; filename="transit.csv"')
        if cookie is not None:
            duration = accounts.LIFETIME if cookie else 0
            self.send_header(
                "Set-Cookie",
                f"tr_session={cookie}; HttpOnly; Path=/; SameSite=Strict; Max-Age={duration}",
            )
        self.end_headers()
        self.wfile.write(payload)

    def read_json(self):
        length = self.headers.get("Content-Length", "0")
        if not length.isdecimal() or len(length) > 10 or self.headers.get("Transfer-Encoding"):
            raise Problem(400, "Неверная длина запроса.")
        if int(length) > MAX_BODY:
            raise Problem(413, "Слишком большой объём данных.")
        if length == "0":
            return {}
        if self.headers.get_content_type() != "application/json":
            raise Problem(415, "Ожидается application/json.")
        try:
            raw = self.rfile.read(int(length)).decode("utf-8")
            data = json.loads(raw)
            json.dumps(data, ensure_ascii=False).encode()
        except (ValueError, RecursionError):
            raise Problem(400, "Проверьте синтаксис JSON.") from None
        if not isinstance(data, dict):
            raise Problem(400, "Ожидается объект JSON.")
        return data

    def dispatch(self):
        try:
            port = self.server.server_port
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            if port == 80:
                hosts.update(("127.0.0.1", "localhost"))
            host = self.headers.get("Host", "").lower()
            origin = self.headers.get("Origin")
            if host not in hosts or (origin and origin != "http://" + host):
                raise Problem(403, "Используйте локальный адрес приложения.")
            url = urlsplit(self.path)
            if self.command == "GET" and url.path in ASSETS:
                name, mime = ASSETS[url.path]
                return self.send(200, (WEB / name).read_bytes(), mime)
            query = dict(parse_qsl(url.query, max_num_fields=40))
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            token = cookies["tr_session"].value if "tr_session" in cookies else ""
            write = self.command != "GET"
            data = self.read_json() if write else {}
            with database.transaction(self.server.db_path, write=write) as db:
                code, payload, cookie = endpoint(db, self.command, url.path, query, data, token)
            mime = "text/csv" if isinstance(payload, bytes) else "application/json"
            self.send(code, payload, mime, cookie)
        except Problem as exc:
            self.send(exc.status, {"error": str(exc)})
        except (CookieError, ValueError):
            self.send(400, {"error": "Проверьте параметры запроса."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            return
        except sqlite3.OperationalError:
            traceback.print_exc()
            self.send(503, {"error": "База данных недоступна. Повторите запрос."})
        except Exception:
            traceback.print_exc()
            self.send(500, {"error": "Внутренняя ошибка. Проверьте терминал сервера."})

    do_GET = do_POST = do_PATCH = do_DELETE = do_PUT = dispatch


def create_server(path, port=8000, demo=True):
    database.initialize(path, demo)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db_path = path
    return server
