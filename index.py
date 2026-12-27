import json
import re
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from hunter.board import (
    add_comment,
    authenticate,
    create_ticket,
    delete_ticket,
    list_tickets,
    make_ticket_store,
    update_ticket,
)

UI_PATH = SRC / "hunter" / "board_ui.html"
_TICKET_RE = re.compile(r"^/api/tickets/(\d+)$")
_COMMENT_RE = re.compile(r"^/api/tickets/(\d+)/comments$")
_MAX_BODY = 65536


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int, html_bytes: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(html_bytes)))
        self.end_headers()
        self.wfile.write(html_bytes)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or "0")
        if length > _MAX_BODY:
            raise ValueError("Request body too large")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError("Invalid JSON payload") from exc
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed

    def _actor(self) -> dict[str, str] | None:
        key = self.headers.get("X-Board-Key", "").strip()
        return authenticate(key)

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        if path == "/":
            self._send_html(200, UI_PATH.read_bytes())
            return
        if path == "/api/me":
            actor = self._actor()
            if not actor:
                self._send_json(401, {"error": "Invalid or missing board key"})
                return
            self._send_json(200, actor)
            return
        if path == "/api/tickets":
            actor = self._actor()
            if not actor:
                self._send_json(401, {"error": "Invalid or missing board key"})
                return
            try:
                tickets = list_tickets(make_ticket_store())
                self._send_json(200, {"actor": actor, "tickets": tickets})
            except Exception:
                self._send_json(500, {"error": "Failed to load work items"})
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        actor = self._actor()
        if not actor:
            self._send_json(401, {"error": "Invalid or missing board key"})
            return
        try:
            payload = self._read_json()
            if path == "/api/tickets":
                ticket = create_ticket(make_ticket_store(), actor, payload)
                self._send_json(201, {"ticket": ticket})
                return
            comment_match = _COMMENT_RE.match(path)
            if comment_match:
                ticket_id = int(comment_match.group(1))
                ticket = add_comment(make_ticket_store(), actor, ticket_id, payload)
                self._send_json(201, {"ticket": ticket})
                return
            self._send_json(404, {"error": "Not found"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except KeyError as exc:
            self._send_json(404, {"error": str(exc).strip("'")})
        except PermissionError as exc:
            self._send_json(403, {"error": str(exc)})
        except Exception:
            self._send_json(500, {"error": "Internal server error"})

    def do_PATCH(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        actor = self._actor()
        if not actor:
            self._send_json(401, {"error": "Invalid or missing board key"})
            return
        match = _TICKET_RE.match(path)
        if not match:
            self._send_json(404, {"error": "Not found"})
            return
        try:
            payload = self._read_json()
            ticket = update_ticket(make_ticket_store(), actor, int(match.group(1)), payload)
            self._send_json(200, {"ticket": ticket})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except KeyError as exc:
            self._send_json(404, {"error": str(exc).strip("'")})
        except PermissionError as exc:
            self._send_json(403, {"error": str(exc)})
        except Exception:
            self._send_json(500, {"error": "Internal server error"})

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path.rstrip("/")
        actor = self._actor()
        if not actor:
            self._send_json(401, {"error": "Invalid or missing board key"})
            return
        match = _TICKET_RE.match(path)
        if not match:
            self._send_json(404, {"error": "Not found"})
            return
        try:
            delete_ticket(make_ticket_store(), actor, int(match.group(1)))
            self._send_json(200, {"deleted": int(match.group(1))})
        except KeyError as exc:
            self._send_json(404, {"error": str(exc).strip("'")})
        except PermissionError as exc:
            self._send_json(403, {"error": str(exc)})
        except Exception:
            self._send_json(500, {"error": "Internal server error"})
