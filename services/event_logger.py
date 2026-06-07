import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from schemas.intent import Intent


BASE_DIR = Path(__file__).resolve().parents[1]
LOG_DIR = BASE_DIR / "logs"
EVENT_LOG = LOG_DIR / "events.jsonl"


def log_conversion_event(
    intent: Intent,
    result: dict,
    input_file: str,
    user_text: str,
    used_ask: bool = False,
) -> dict[str, Any]:
    output_file = result.get("output_file")
    record = {
        "event_id": create_event_id("conversion"),
        "event_type": "conversion",
        "timestamp": current_timestamp(),
        "action": intent.action,
        "source_format": intent.source_format,
        "target_format": intent.target_format,
        "success": result.get("success"),
        "elapsed_seconds": result.get("elapsed_seconds"),
        "input_suffix": Path(input_file).suffix.lower(),
        "output_suffix": Path(output_file).suffix.lower() if output_file else None,
        "intermediate_suffix": Path(result["intermediate_file"]).suffix.lower()
        if result.get("intermediate_file")
        else None,
        "output_filename_requested": bool(get_output_filename(intent)),
        "user_goal": get_optional_field(intent, "user_goal"),
        "unsupported_reason": get_optional_field(intent, "unsupported_reason"),
        "edit_summary": result.get("edit_summary"),
        "used_ask": used_ask,
        "user_text_length": len(user_text.strip()),
        "error": result.get("error"),
    }
    return write_event(record)


def log_ask_event(intent: Intent, input_file: str, user_text: str) -> dict[str, Any]:
    record = {
        "event_id": create_event_id("ask"),
        "event_type": "ask",
        "timestamp": current_timestamp(),
        "action": intent.action,
        "source_format": intent.source_format,
        "target_format": intent.target_format,
        "input_suffix": Path(input_file).suffix.lower(),
        "used_ask": True,
        "user_goal": get_optional_field(intent, "user_goal"),
        "unsupported_reason": get_optional_field(intent, "unsupported_reason"),
        "suggested_next_step": get_optional_field(intent, "suggested_next_step"),
        "user_text_length": len(user_text.strip()),
        "question": intent.question,
    }
    return write_event(record)


def log_user_feedback(
    rating: str,
    issue_type: str | None,
    expected_action: str | None,
    comment: str,
    last_event: dict[str, Any] | None,
    feedback_for_event_id: str | None = None,
) -> dict[str, Any]:
    record = {
        "event_id": create_event_id("feedback"),
        "event_type": "user_feedback",
        "timestamp": current_timestamp(),
        "feedback_for_event_id": feedback_for_event_id or safe_get(last_event, "event_id"),
        "rating": rating,
        "issue_type": issue_type,
        "expected_action": expected_action,
        "comment": comment.strip(),
        "action": safe_get(last_event, "action"),
        "success": safe_get(last_event, "success"),
        "elapsed_seconds": safe_get(last_event, "elapsed_seconds"),
        "input_suffix": safe_get(last_event, "input_suffix"),
        "output_suffix": safe_get(last_event, "output_suffix"),
    }
    return write_event(record)


def write_event(record: dict[str, Any]) -> dict[str, Any]:
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    with open(EVENT_LOG, "a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")

    return record


def current_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_event_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def safe_get(data: dict[str, Any] | None, key: str) -> Any:
    if not data:
        return None

    return data.get(key)


def get_output_filename(intent: Intent) -> str | None:
    return getattr(intent, "output_filename", None)


def get_optional_field(intent: Intent, field_name: str) -> str | None:
    return getattr(intent, field_name, None)
