"""HTTP routes and local SQLite chat history for the Polimi website."""

import json
import re
import sqlite3
import traceback
from contextlib import closing
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from .chat import PolimiChat

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).with_name("static")
STATIC = {
    "/": (ASSETS / "index.html", "text/html; charset=utf-8"),
    "/app.css": (ASSETS / "app.css", "text/css; charset=utf-8"),
    "/app.js": (ASSETS / "app.js", "text/javascript; charset=utf-8"),
}
PDFS = {
    "Course of Study Regulations.pdf",
    "Course of Study Regulations Architecture.pdf",
    "Course of Study Regulations Electrical.pdf",
}
ID = re.compile(r"[0-9a-f]{32}")
CHAT_PATH = re.compile(r"/api/chats/([0-9a-f]{32})(/messages)?")
SESSION_COOKIE = "polimi_chat_session"


class History:
    """Persist each transcript and its agent state in the same commit."""

    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as database:
            database.execute("PRAGMA journal_mode=WAL")
            database.execute("""
                CREATE TABLE IF NOT EXISTS chats (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, title TEXT NOT NULL,
                    messages TEXT NOT NULL DEFAULT '[]', state TEXT,
                    revision INTEGER NOT NULL DEFAULT 0,
                    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            database.execute("CREATE INDEX IF NOT EXISTS chats_owner ON chats(owner, updated)")

    def connect(self):
        database = sqlite3.connect(self.path, timeout=10)
        database.row_factory = sqlite3.Row
        return database

    def list(self, owner):
        with closing(self.connect()) as database:
            return [dict(row) for row in database.execute(
                "SELECT id, title FROM chats WHERE owner = ? ORDER BY updated DESC, rowid DESC",
                (owner,),
            )]

    def get(self, owner, chat_id):
        with closing(self.connect()) as database:
            return database.execute("SELECT * FROM chats WHERE owner = ? AND id = ?", (owner, chat_id)).fetchone()

    def create(self, owner):
        chat_id = uuid4().hex
        with closing(self.connect()) as database, database:
            database.execute("INSERT INTO chats (id, owner, title) VALUES (?, ?, ?)", (chat_id, owner, "New chat"))
        return {"id": chat_id, "title": "New chat", "messages": []}

    def append(self, owner, chat, messages, state):
        stored_state = {**state, "tracks": sorted(state["tracks"])}
        title = chat["title"]
        if chat["revision"] == 0:
            title = " ".join(messages[0]["text"].split())
            title = title if len(title) <= 56 else title[:55].rstrip() + "…"
        with closing(self.connect()) as database, database:
            change = database.execute("""
                UPDATE chats SET title = ?, messages = ?, state = ?,
                    revision = revision + 1, updated = strftime('%Y-%m-%d %H:%M:%f','now')
                WHERE owner = ? AND id = ? AND revision = ?
            """, (title, json.dumps(messages, ensure_ascii=False), json.dumps(stored_state),
                  owner, chat["id"], chat["revision"]))
            if change.rowcount != 1:
                return None
        return {"id": chat["id"], "title": title, "messages": messages}


def handler_for(history, chat_factory):
    class Handler(BaseHTTPRequestHandler):
        def parse_request(self):
            if not super().parse_request():
                return False
            host = self.headers.get("Host", "").partition(":")[0].lower()
            if host not in {"127.0.0.1", "localhost"}:
                self.send_error(HTTPStatus.FORBIDDEN)
                return False
            return True

        def session(self):
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
            except CookieError:
                pass
            entry = cookie.get(SESSION_COOKIE)
            if entry and ID.fullmatch(entry.value):
                return entry.value
            self.new_owner = uuid4().hex
            return self.new_owner

        def send_bytes(self, status, data, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'")
            if getattr(self, "new_owner", None):
                self.send_header("Set-Cookie", f"{SESSION_COOKIE}={self.new_owner}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")
            self.end_headers()
            self.wfile.write(data)

        def json(self, status, payload):
            self.send_bytes(status, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in STATIC:
                if path == "/":
                    self.session()
                file, content_type = STATIC[path]
                return self.send_bytes(HTTPStatus.OK, file.read_bytes(), content_type)
            if path.startswith("/sources/"):
                name = unquote(path.removeprefix("/sources/"))
                if name in PDFS and (ROOT / name).is_file():
                    return self.send_bytes(HTTPStatus.OK, (ROOT / name).read_bytes(), "application/pdf")
            match = CHAT_PATH.fullmatch(path)
            if path == "/api/chats":
                return self.json(HTTPStatus.OK, history.list(self.session()))
            if match and not match[2]:
                chat = history.get(self.session(), match[1])
                if chat is not None:
                    return self.json(HTTPStatus.OK, {
                        "id": chat["id"], "title": chat["title"], "messages": json.loads(chat["messages"]),
                    })
            self.json(HTTPStatus.NOT_FOUND, {"error": "Chat or resource not found."})

        def do_POST(self):
            origin = self.headers.get("Origin")
            if origin and urlsplit(origin).netloc != self.headers.get("Host"):
                return self.json(HTTPStatus.FORBIDDEN, {"error": "This request must come from the chat website."})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.headers.get_content_type() != "application/json" or not 1 <= length <= 16384:
                    raise ValueError
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError
            except (ValueError, UnicodeError):
                return self.json(HTTPStatus.BAD_REQUEST, {"error": "Send a valid JSON request."})
            path = urlsplit(self.path).path
            owner = self.session()
            if path == "/api/chats":
                return self.json(HTTPStatus.CREATED, history.create(owner))
            match = CHAT_PATH.fullmatch(path)
            if not match or not match[2]:
                return self.json(HTTPStatus.NOT_FOUND, {"error": "Chat not found."})
            chat = history.get(owner, match[1])
            if chat is None:
                return self.json(HTTPStatus.NOT_FOUND, {"error": "Chat not found."})
            message = payload.get("text")
            if not isinstance(message, str) or not 1 <= len(message.strip()) <= 2000:
                return self.json(HTTPStatus.BAD_REQUEST, {"error": "Enter a message of 1–2,000 characters."})
            try:
                service = chat_factory()
                if chat["state"]:
                    service.state = json.loads(chat["state"])
                    service.state["tracks"] = set(service.state["tracks"])
                reply = service.ask(message)
            except Exception:
                traceback.print_exc()
                return self.json(HTTPStatus.SERVICE_UNAVAILABLE, {
                    "error": "The search service could not finish. Check the Python terminal, then retry.",
                })
            messages = json.loads(chat["messages"])
            assistant_message = {
                "role": "assistant", "text": reply["answer"],
                "action": reply["action"], "sources": reply["sources"],
            }
            for key in ("status", "intent", "missing", "options"):
                if key in reply:
                    assistant_message[key] = reply[key]
            messages.extend([{"role": "user", "text": message.strip()}, assistant_message])
            result = history.append(owner, chat, messages, service.state)
            if result is None:
                return self.json(HTTPStatus.CONFLICT, {"error": "This chat changed in another tab. Refresh and retry."})
            self.json(HTTPStatus.OK, result)

    return Handler


def serve(port, history_path=ROOT / "data" / "web_chat.sqlite3", chat_factory=PolimiChat):
    server = ThreadingHTTPServer(("127.0.0.1", port), handler_for(History(history_path), chat_factory))
    print(f"Polimi Study Plan is running at http://127.0.0.1:{port}", flush=True)
    with server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
