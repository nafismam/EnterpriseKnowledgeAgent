"""Integration tests for the local web API and durable chat state."""

from contextlib import contextmanager
from http.cookiejar import CookieJar
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

from webapp.agent import new_conversation
from webapp.server import History, handler_for


class TestChat:
    """A small agent double that exposes whether conversation state survives."""

    def __init__(self):
        self.state = new_conversation()

    def ask(self, message):
        if message == "Which host will guarantee my placement?":
            return {
                "answer": "I couldn't verify a guaranteed placement.",
                "intent": "Placement guarantee",
                "status": "related",
                "options": ["What placements does the programme describe?"],
                "action": "Searched the regulations.",
                "sources": [{"number": 1, "pdf": "regulations.pdf", "page": 8, "section": "Placements"}],
            }
        if self.state["pending_question"]:
            answer = f"{self.state['pending_question']} → {message}"
            self.state["pending_question"] = None
        else:
            answer = "Which programme?"
            self.state["pending_question"] = message
            self.state["tracks"].add("T2I")
        return {"answer": answer, "action": "Test action", "sources": []}


@contextmanager
def local_server(path):
    history = History(path)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(history, TestChat)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def request(client, url, data=None, headers=None):
    if data is not None:
        headers = {"Content-Type": "application/json", **(headers or {})}
        data = json.dumps(data).encode()
    with client.open(Request(url, data, headers or {}), timeout=5) as response:
        return json.load(response)


class WebsiteTests(unittest.TestCase):
    def test_restart_resume_new_chat_and_browser_isolation(self):
        client = build_opener(HTTPCookieProcessor(CookieJar()))
        other = build_opener(HTTPCookieProcessor(CookieJar()))
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "chat.sqlite3"
            with local_server(path) as url:
                chat = request(client, url + "/api/chats", {})
                route = "/api/chats/" + chat["id"]
                turn = request(client, url + route + "/messages", {"text": "Internship?"})
                self.assertEqual(turn["messages"][-1]["text"], "Which programme?")
            with local_server(path) as url:
                self.assertEqual(request(client, url + "/api/chats")[0]["title"], "Internship?")
                stored = request(client, url + route)
                self.assertEqual(len(stored["messages"]), 2)
                reply = request(client, url + route + "/messages", {"text": "Arch"})
                self.assertEqual(reply["messages"][-1]["text"], "Internship? → Arch")
                self.assertEqual(request(client, url + "/api/chats", {})["messages"], [])
                self.assertEqual(request(other, url + "/api/chats"), [])
                with self.assertRaises(HTTPError) as rejected:
                    request(other, url + route)
                self.assertEqual(rejected.exception.code, 404)

    def test_related_suggestions_are_saved_with_the_source(self):
        client = build_opener(HTTPCookieProcessor(CookieJar()))
        with TemporaryDirectory() as temporary, local_server(Path(temporary) / "chat.sqlite3") as url:
            chat = request(client, url + "/api/chats", {})
            route = "/api/chats/" + chat["id"]
            request(client, url + route + "/messages", {"text": "Which host will guarantee my placement?"})
            saved = request(client, url + route)["messages"][-1]
            self.assertEqual(saved["status"], "related")
            self.assertEqual(saved["options"], ["What placements does the programme describe?"])
            self.assertEqual(saved["sources"][0]["page"], 8)

    def test_rejects_bad_requests_and_stale_writes(self):
        client = build_opener(HTTPCookieProcessor(CookieJar()))
        with TemporaryDirectory() as temporary:
            path = Path(temporary) / "chat.sqlite3"
            with local_server(path) as url:
                chat = request(client, url + "/api/chats", {})
                endpoint = url + "/api/chats/" + chat["id"] + "/messages"
                with self.assertRaises(HTTPError) as bad_message:
                    request(client, endpoint, {"text": "   "})
                self.assertEqual(bad_message.exception.code, 400)
                with self.assertRaises(HTTPError) as origin:
                    request(client, endpoint, {"text": "Test"}, {"Origin": "https://example.com"})
                self.assertEqual(origin.exception.code, 403)

            history = History(path)
            chat_id = history.create("test-owner")["id"]
            original = history.get("test-owner", chat_id)
            message = [{"role": "user", "text": "First turn"}]
            self.assertIsNotNone(history.append("test-owner", original, message, new_conversation()))
            self.assertIsNone(history.append("test-owner", original, message, new_conversation()))
