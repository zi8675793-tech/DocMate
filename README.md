# DocMate

DocMate is an AI-native document processing agent. It understands a user's natural-language document request, chooses the right tool, executes the task, records user feedback, and turns usage logs into product iteration insights.

The current main entry is the web experience in `frontend/`, served by the FastAPI backend in `api_server.py`.

## What It Does

- Converts Word documents to PDF.
- Converts PDF files to Word documents by extracting text.
- Edits Word document text with rule-based logic and LLM-assisted rewriting.
- Supports combined editing and PDF export.
- Saves conversation history so users can reopen previous document sessions.
- Records conversion, ask, and user feedback events with unique event IDs.
- Provides a product analysis script for success rate, dissatisfaction rate, common failure reasons, user goals, and AI-assisted product recommendations.

## Why It Is an Agent

DocMate is not only a file converter. It has a simple agent workflow:

1. Parse the user's natural-language request into a structured `Intent`.
2. Decide whether to execute a tool or ask a clarifying question.
3. Validate the uploaded file and selected action.
4. Call the matching document tool.
5. Return a result link and a human-readable response.
6. Log the event and collect feedback for future product iteration.

## Project Structure

```text
doc-agent/
  api_server.py              # FastAPI backend and static frontend server
  main.py                    # Optional CLI entry
  requirements.txt           # Python dependencies
  .env.example               # Example LLM configuration

  agent/
    intent_parser.py         # Natural-language intent parsing
    orchestrator.py          # Tool orchestration
    document_editor.py       # Word text editing workflow
    prompts.py               # LLM prompts
    response_builder.py      # User-facing response generation

  tools/
    word_to_pdf_tool.py      # Word -> PDF conversion
    pdf_to_word_tool.py      # PDF -> Word conversion
    word_edit_tool.py        # Word paragraph extraction and editing
    file_validator.py        # File type and action validation

  services/
    llm_client.py            # LLM API wrapper
    event_logger.py          # JSONL event logging
    session_store.py         # Conversation history storage

  schemas/
    intent.py                # Pydantic intent schema

  frontend/
    index.html
    assets/
      app.jsx
      chat.jsx
      composer.jsx
      sidebar.jsx
      data.jsx
      styles.css

  scripts/
    analyze_events.py        # Product analytics from event logs
    test_agent.py            # Local regression tests

  uploads/                   # Runtime uploads, ignored by Git
  outputs/                   # Runtime outputs, ignored by Git
  logs/                      # Runtime logs, ignored by Git
```

## Tech Stack

- Python
- FastAPI
- Pydantic
- OpenAI-compatible LLM API
- python-docx
- docx2pdf
- pdfplumber
- React UMD + browser Babel for the prototype frontend

## Setup

Python 3.12 is recommended for local development.

```powershell
cd "D:\word to pdf\doc-agent"
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create a local `.env` file:

```powershell
copy .env.example .env
```

Then edit `.env`:

```env
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-chat
```

`LLM_BASE_URL` and `LLM_MODEL` can also be changed to another OpenAI-compatible provider.

## Run The Web App

```powershell
.\.venv\Scripts\activate
python -m uvicorn api_server:app --host 127.0.0.1 --port 8000 --reload
```

Open:

```text
http://127.0.0.1:8000
```

The backend serves both the API and the frontend page.

## Optional CLI Usage

```powershell
python main.py --file uploads/example.docx --text "帮我把这个 Word 转成 PDF"
```

You can also force an action:

```powershell
python main.py --action word_to_pdf --file uploads/example.docx
```

## Event Logging And Product Analysis

DocMate writes event data to `logs/events.jsonl`.

Event types include:

- `conversion`
- `ask`
- `user_feedback`

Run the analytics script:

```powershell
python scripts/analyze_events.py
```

Run with AI-assisted product analysis:

```powershell
python scripts/analyze_events.py --ai
```

The analysis focuses on:

- Total conversions
- Success rate
- Average processing time
- Dissatisfaction rate
- Common issue types
- Unsupported reasons
- Frequent user goals
- Suggested product priorities

## API Overview

- `GET /api/health`
- `POST /api/tasks`
- `POST /api/feedback`
- `GET /api/sessions`
- `GET /api/sessions/{session_id}`
- `POST /api/sessions`

## Current Limitations

- Word to PDF conversion depends on local Word automation through `docx2pdf`, so it works best on Windows with Microsoft Word installed.
- PDF to Word currently focuses on text extraction. Complex scanned PDFs, tables, and image-heavy layouts are not fully reconstructed.
- The frontend is a prototype served directly from static files and CDN scripts, not a production build pipeline.
- Runtime uploads, outputs, logs, and local `.env` files are intentionally excluded from Git.

## Product Positioning

DocMate is designed as a document workflow agent and product feedback collector. The important part is not only completing conversions, but also learning from failed tasks, ambiguous user requests, and post-result feedback.

This makes it useful as an AI product prototype: it connects user intent, tool execution, experience feedback, and product iteration analysis in one loop.
