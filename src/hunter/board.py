from __future__ import annotations

import hmac
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from hunter.notify import send

log = logging.getLogger("hunter.board")

VALID_TYPES = ("bug", "feature", "nitpick")
VALID_STATES = ("new", "active", "resolved")
VALID_PRIORITIES = (1, 2, 3, 4)

STATE_LABELS = {
    "new": "New",
    "active": "Active",
    "resolved": "Resolved",
}
TYPE_LABELS = {"bug": "Bug", "feature": "Feature", "nitpick": "Nitpick"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _clean_url(value: str) -> str:
    url = value.strip()
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Listing URL must start with http:// or https://")
    return url[:500]


def authenticate(key: str) -> dict[str, str] | None:
    if not key:
        return None
    pm_key = os.environ.get("BOARD_PM_KEY", "")
    dev_key = os.environ.get("BOARD_DEV_KEY", "")
    if dev_key and hmac.compare_digest(key, dev_key):
        return {"role": "dev", "name": "Petar"}
    if pm_key and hmac.compare_digest(key, pm_key):
        return {"role": "pm", "name": "Svetlana"}
    return None


class LocalTicketStore:
    def __init__(self, path: str = "data/tickets.json") -> None:
        self._path = Path(path)

    def load(self) -> dict[str, Any]:
        if not self._path.exists():
            return {"next_id": 101, "tickets": []}
        return json.loads(self._path.read_text(encoding="utf-8"))

    def save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


class BlobTicketStore:
    def __init__(self, pathname: str = "tickets.json") -> None:
        from vercel.blob import sync as blob

        self._blob = blob
        self._pathname = pathname

    def load(self) -> dict[str, Any]:
        try:
            try:
                result = self._blob.get_blob(self._pathname, access="private", use_cache=False)
            except TypeError:
                meta = self._blob.head_blob(self._pathname)
                sep = "&" if "?" in meta.url else "?"
                result = self._blob.get_blob(f"{meta.url}{sep}cache=0", access="private")
            return json.loads(result.body.decode("utf-8"))
        except self._blob.BlobNotFoundError:
            return {"next_id": 101, "tickets": []}

    def save(self, data: dict[str, Any]) -> None:
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._blob.put_blob(
            self._pathname,
            payload,
            access="private",
            allow_overwrite=True,
            content_type="application/json",
            cache_control_max_age=0,
        )


def make_ticket_store() -> LocalTicketStore | BlobTicketStore:
    if os.environ.get("BLOB_READ_WRITE_TOKEN") or os.environ.get("BLOB_STORE_ID"):
        return BlobTicketStore()
    return LocalTicketStore()


def _ticket_link(actor_role: str, ticket_id: int) -> str:
    base = os.environ.get("BOARD_URL", "https://apartment-hunting-eight.vercel.app").rstrip("/")
    key_env = "BOARD_DEV_KEY" if actor_role == "pm" else "BOARD_PM_KEY"
    key = os.environ.get(key_env, "")
    if not key:
        return base
    return f"{base}/?k={key}&ticket={ticket_id}"


def _notify(role: str, text: str, ticket_id: int | None = None) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        return
    # PM actions notify Dev; Dev actions notify PM.
    target_env = "DEV_TELEGRAM_CHAT_ID" if role == "pm" else "TELEGRAM_CHAT_ID"
    chat_id = os.environ.get(target_env, "")
    if not chat_id:
        return
    if ticket_id is not None:
        text = f"{text}\n{_ticket_link(role, ticket_id)}"
    try:
        send(token, chat_id, text)
    except Exception:
        log.exception("board telegram notify failed")


def list_tickets(store: LocalTicketStore | BlobTicketStore) -> list[dict[str, Any]]:
    data = store.load()
    tickets = data.get("tickets", [])
    return sorted(tickets, key=lambda t: t.get("id", 0), reverse=True)


def create_ticket(
    store: LocalTicketStore | BlobTicketStore,
    actor: dict[str, str],
    payload: dict[str, Any],
) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    if not title:
        raise ValueError("Title is required")
    if len(title) > 200:
        raise ValueError("Title must be 200 characters or fewer")

    item_type = str(payload.get("type") or "bug").strip().lower()
    if item_type not in VALID_TYPES:
        raise ValueError("Invalid work item type")

    try:
        priority = int(payload.get("priority", 2))
    except (TypeError, ValueError) as exc:
        raise ValueError("Priority must be 1, 2, 3, or 4") from exc
    if priority not in VALID_PRIORITIES:
        raise ValueError("Priority must be 1, 2, 3, or 4")

    description = str(payload.get("description") or "").strip()[:4000]
    listing_url = _clean_url(str(payload.get("listing_url") or ""))
    initial_state = str(payload.get("state") or "new").strip().lower()
    if initial_state not in VALID_STATES or actor["role"] != "dev":
        initial_state = "new"
    is_demo = bool(payload.get("demo")) and actor["role"] == "dev"

    data = store.load()
    ticket_id = int(data.get("next_id", 101))
    now = _now_iso()
    ticket = {
        "id": ticket_id,
        "type": item_type,
        "title": title,
        "description": description,
        "listing_url": listing_url,
        "state": initial_state,
        "priority": priority,
        "reporter": str(payload.get("reporter") or actor["name"]) if is_demo else actor["name"],
        "assignee": "Petar",
        "demo": is_demo,
        "created_at": now,
        "updated_at": now,
        "comments": [],
    }
    data["next_id"] = ticket_id + 1
    data.setdefault("tickets", []).append(ticket)
    store.save(data)

    if actor["role"] == "pm" and not is_demo:
        lines = [
            f"Boards · New {TYPE_LABELS[item_type]} #{ticket_id} [P{priority}]",
            f"From {actor['name']}: {title}",
        ]
        if description:
            lines.append(description[:280])
        if listing_url:
            lines.append(listing_url)
        _notify("pm", "\n".join(lines), ticket_id)

    return ticket


def update_ticket(
    store: LocalTicketStore | BlobTicketStore,
    actor: dict[str, str],
    ticket_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    data = store.load()
    tickets = data.get("tickets", [])
    ticket = next((t for t in tickets if t.get("id") == ticket_id), None)
    if ticket is None:
        raise KeyError(f"Work item #{ticket_id} not found")

    old_state = ticket["state"]
    changed = False

    if "state" in payload:
        new_state = str(payload["state"]).strip().lower()
        if new_state not in VALID_STATES:
            raise ValueError("Invalid state")
        if new_state != old_state:
            ticket["state"] = new_state
            changed = True

    if "type" in payload:
        new_type = str(payload["type"]).strip().lower()
        if new_type not in VALID_TYPES:
            raise ValueError("Invalid work item type")
        if new_type != ticket.get("type"):
            ticket["type"] = new_type
            changed = True

    if "priority" in payload:
        try:
            new_priority = int(payload["priority"])
        except (TypeError, ValueError) as exc:
            raise ValueError("Priority must be 1, 2, 3, or 4") from exc
        if new_priority not in VALID_PRIORITIES:
            raise ValueError("Priority must be 1, 2, 3, or 4")
        if new_priority != ticket.get("priority"):
            ticket["priority"] = new_priority
            changed = True

    if "title" in payload:
        new_title = str(payload["title"]).strip()
        if not new_title or len(new_title) > 200:
            raise ValueError("Title must be 1-200 characters")
        if new_title != ticket.get("title"):
            ticket["title"] = new_title
            changed = True

    if "description" in payload:
        new_desc = str(payload["description"]).strip()[:4000]
        if new_desc != ticket.get("description"):
            ticket["description"] = new_desc
            changed = True

    if "listing_url" in payload:
        new_url = _clean_url(str(payload["listing_url"]))
        if new_url != ticket.get("listing_url"):
            ticket["listing_url"] = new_url
            changed = True

    if changed:
        ticket["updated_at"] = _now_iso()
        store.save(data)
        if ticket["state"] != old_state and not ticket.get("demo"):
            _notify(
                actor["role"],
                f"Boards · #{ticket_id} moved to {STATE_LABELS[ticket['state']]} by {actor['name']}\n{ticket['title']}",
                ticket_id,
            )

    return ticket


def add_comment(
    store: LocalTicketStore | BlobTicketStore,
    actor: dict[str, str],
    ticket_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    body = str(payload.get("body") or "").strip()
    if not body:
        raise ValueError("Comment cannot be empty")
    if len(body) > 2000:
        raise ValueError("Comment must be 2000 characters or fewer")

    data = store.load()
    tickets = data.get("tickets", [])
    ticket = next((t for t in tickets if t.get("id") == ticket_id), None)
    if ticket is None:
        raise KeyError(f"Work item #{ticket_id} not found")

    now = _now_iso()
    comment = {
        "id": f"c_{len(ticket.get('comments', [])) + 1}_{int(datetime.now(timezone.utc).timestamp())}",
        "author": actor["name"],
        "role": actor["role"],
        "body": body,
        "created_at": now,
    }
    ticket.setdefault("comments", []).append(comment)
    ticket["updated_at"] = now
    store.save(data)

    if not ticket.get("demo"):
        _notify(
            actor["role"],
            f"Boards · Comment on #{ticket_id} ({ticket['title']})\n{actor['name']}: {body[:300]}",
            ticket_id,
        )
    return ticket


def delete_ticket(
    store: LocalTicketStore | BlobTicketStore,
    actor: dict[str, str],
    ticket_id: int,
) -> None:
    if actor["role"] != "dev":
        raise PermissionError("Only Dev can delete work items")
    data = store.load()
    tickets = data.get("tickets", [])
    kept = [t for t in tickets if t.get("id") != ticket_id]
    if len(kept) == len(tickets):
        raise KeyError(f"Work item #{ticket_id} not found")
    data["tickets"] = kept
    store.save(data)
