from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.intent_parser import parse_intent
from agent.orchestrator import run_conversion
from services.event_logger import (
    log_ask_event,
    log_conversion_event,
    log_user_feedback,
)
from services.llm_client import is_llm_configured
from services.session_store import (
    get_session,
    list_sessions,
    save_session,
)


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
ALLOWED_SUFFIXES = {".docx", ".pdf"}

UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

app = FastAPI(title="DocMate API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if (FRONTEND_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")


class FeedbackPayload(BaseModel):
    feedback_for_event_id: str | None = None
    rating: Literal["满意", "不满意"]
    issue_type: str | None = None
    expected_action: str | None = None
    comment: str = ""
    action: str | None = None
    success: bool | None = None
    elapsed_seconds: float | None = None
    input_suffix: str | None = None
    output_suffix: str | None = None


class SessionSavePayload(BaseModel):
    session_id: str | None = None
    title: str = "新会话"
    active_file: dict[str, Any] | None = None
    messages: list[dict[str, Any]] = []
    done: bool = True


@app.get("/")
def index() -> FileResponse:
    return frontend_index()


@app.get("/index.html")
def frontend_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html 不存在")
    return FileResponse(index_path)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "name": "DocMate API",
        "llm_configured": is_llm_configured(),
        "supported_formats": sorted(ALLOWED_SUFFIXES),
    }


@app.get("/api/sessions")
def session_history() -> dict[str, Any]:
    return {"sessions": list_sessions()}


@app.get("/api/sessions/{session_id}")
def session_detail(session_id: str) -> dict[str, Any]:
    try:
        session = get_session(session_id)
    except ValueError:
        session = None

    if not session:
        raise HTTPException(status_code=404, detail="没有找到这个历史会话")

    return session


@app.post("/api/sessions")
def upsert_session(payload: SessionSavePayload) -> dict[str, Any]:
    try:
        session = save_session(
            session_id=payload.session_id,
            title=payload.title,
            active_file=payload.active_file,
            messages=payload.messages,
            done=payload.done,
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="session_id 格式不正确")

    return {
        "session_id": session["session_id"],
        "session": session,
        "summary": {
            "session_id": session["session_id"],
            "title": session["title"],
            "updated_at": session["updated_at"],
            "created_at": session["created_at"],
            "done": session["done"],
            "active_file": session["active_file"],
        },
    }


@app.post("/api/tasks")
async def run_task(
    request: Request,
    text: str = Form(...),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    user_text = text.strip()
    if not user_text:
        raise HTTPException(status_code=400, detail="请输入你想处理文档的需求")

    input_path, original_name = await save_upload(file)
    intent = parse_intent(user_text, str(input_path))

    if intent.action == "ask":
        event = log_ask_event(intent, str(input_path), user_text)
        return {
            "type": "ask",
            "event_id": event["event_id"],
            "action": intent.action,
            "source_format": intent.source_format,
            "target_format": intent.target_format,
            "question": intent.question,
            "user_goal": intent.user_goal,
            "unsupported_reason": intent.unsupported_reason,
            "suggested_next_step": intent.suggested_next_step,
            "input_file": original_name,
        }

    result = run_conversion(
        action=intent.action,
        file_path=str(input_path),
        output_dir=str(OUTPUT_DIR),
        output_filename=intent.output_filename
        or build_default_output_filename(original_name, intent.action),
        user_text=user_text,
    )
    event = log_conversion_event(intent, result, str(input_path), user_text)

    output_file = result.get("output_file")
    output_name = Path(output_file).name if output_file else None

    return {
        "type": "result",
        "event_id": event["event_id"],
        "success": result.get("success"),
        "action": intent.action,
        "source_format": intent.source_format,
        "target_format": intent.target_format,
        "input_file": original_name,
        "output_file": output_name,
        "download_url": build_output_url(request, output_name) if output_name else None,
        "elapsed_seconds": result.get("elapsed_seconds"),
        "edit_summary": result.get("edit_summary"),
        "intermediate_file": Path(result["intermediate_file"]).name
        if result.get("intermediate_file")
        else None,
        "error": result.get("error"),
    }


@app.post("/api/feedback")
def record_feedback(payload: FeedbackPayload) -> dict[str, Any]:
    last_event = payload.model_dump()
    event = log_user_feedback(
        rating=payload.rating,
        issue_type=payload.issue_type,
        expected_action=payload.expected_action,
        comment=payload.comment,
        last_event=last_event,
        feedback_for_event_id=payload.feedback_for_event_id,
    )
    return {"ok": True, "event_id": event["event_id"]}


async def save_upload(file: UploadFile) -> tuple[Path, str]:
    original_name = Path(file.filename or "").name
    suffix = Path(original_name).suffix.lower()

    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=400, detail="目前只支持上传 .docx 或 .pdf 文件")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传的文件是空文件")

    saved_name = f"{uuid4().hex}_{original_name}"
    saved_path = UPLOAD_DIR / saved_name
    saved_path.write_bytes(content)
    return saved_path, original_name


def build_default_output_filename(input_name: str, action: str) -> str:
    stem = Path(input_name).stem
    if action in {"word_to_pdf", "edit_word_to_pdf"}:
        return f"{stem}.pdf"
    if action in {"pdf_to_word", "edit_document"}:
        return f"{stem}.docx"
    return input_name


def build_output_url(request: Request, output_name: str | None) -> str | None:
    if not output_name:
        return None

    base_url = str(request.base_url).rstrip("/")
    return f"{base_url}/outputs/{quote(output_name)}"
