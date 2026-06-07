import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


BASE_DIR = Path(__file__).resolve().parents[1]
SESSION_DIR = BASE_DIR / "logs" / "conversations"


def list_sessions(limit: int = 30) -> list[dict[str, Any]]:
    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    sessions = []

    for path in SESSION_DIR.glob("session_*.json"):
        data = read_json(path)
        if data:
            sessions.append(build_summary(data))

    sessions.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
    return sessions[:limit]


def get_session(session_id: str) -> dict[str, Any] | None:
    path = session_path(session_id)
    if not path.exists():
        return None

    return read_json(path)


def save_session(
    session_id: str | None,
    title: str,
    active_file: dict[str, Any] | None,
    messages: list[dict[str, Any]],
    done: bool,
) -> dict[str, Any]:
    SESSION_DIR.mkdir(parents=True, exist_ok=True)

    now = current_timestamp()
    if session_id:
        existing = get_session(session_id) or {}
        safe_session_id = existing.get("session_id") or session_id
        created_at = existing.get("created_at") or now
    else:
        safe_session_id = create_session_id()
        created_at = now

    record = {
        "session_id": safe_session_id,
        "title": title.strip() or infer_title(messages),
        "created_at": created_at,
        "updated_at": now,
        "done": done,
        "active_file": active_file,
        "messages": messages,
    }

    path = session_path(safe_session_id)
    path.write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return record


def build_summary(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": session.get("session_id"),
        "title": session.get("title") or "未命名会话",
        "updated_at": session.get("updated_at"),
        "created_at": session.get("created_at"),
        "done": session.get("done", True),
        "active_file": session.get("active_file"),
    }


def infer_title(messages: list[dict[str, Any]]) -> str:
    for message in messages:
        if message.get("type") == "user" and message.get("text"):
            return str(message["text"])[:40]
    return "新会话"


def session_path(session_id: str) -> Path:
    if not session_id.startswith("session_"):
        raise ValueError("invalid session_id")
    return SESSION_DIR / f"{session_id}.json"


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def current_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_session_id() -> str:
    return f"session_{uuid4().hex}"
