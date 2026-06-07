import json
import os
import py_compile
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


from agent import intent_parser
from agent.intent_parser import parse_intent, parse_llm_intent
from agent.orchestrator import run_conversion
from agent.document_editor import normalize_edit_plan, select_editable_paragraphs
from scripts.analyze_events import build_summary
from agent.response_builder import (
    build_ask_message,
    build_error_message,
    build_success_message,
    build_understanding_message,
)
from docx import Document
from pydantic import ValidationError
from schemas.intent import Intent
from services import event_logger
from services.llm_client import LLMConfigError
from tools.file_validator import validate_action_file_match, validate_file
from tools.word_edit_tool import build_delete_last_sentence_edits, apply_word_text_edits


class TestRunner:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0
        self.skipped = 0

    def run(self, name: str, func) -> None:
        try:
            func()
        except SkipTest as error:
            self.skipped += 1
            print(f"[SKIP] {name}: {error}")
        except Exception as error:
            self.failed += 1
            print(f"[FAIL] {name}: {type(error).__name__}: {error}")
        else:
            self.passed += 1
            print(f"[PASS] {name}")

    def summary(self) -> int:
        total = self.passed + self.failed + self.skipped
        print()
        print(f"Total: {total}, Passed: {self.passed}, Failed: {self.failed}, Skipped: {self.skipped}")
        return 1 if self.failed else 0


class SkipTest(Exception):
    pass


def assert_true(value: bool, message: str) -> None:
    if not value:
        raise AssertionError(message)


def assert_equal(actual, expected, message: str = "") -> None:
    if actual != expected:
        detail = f"actual={actual!r}, expected={expected!r}"
        raise AssertionError(f"{message} {detail}".strip())


@contextmanager
def force_rule_based_intent_parser():
    original_call_llm = intent_parser.call_llm

    def fake_call_llm(*args, **kwargs):
        raise LLMConfigError("test mode: skip remote llm")

    intent_parser.call_llm = fake_call_llm
    try:
        yield
    finally:
        intent_parser.call_llm = original_call_llm


def create_test_docx(path: Path, text: str = "Hello Word Agent") -> None:
    document = Document()
    document.add_heading("Agent Test Document", level=1)
    document.add_paragraph(text)
    document.save(path)


def create_test_pdf(path: Path, text: str = "Hello PDF Agent") -> None:
    safe_text = text.encode("latin-1", errors="replace").decode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    stream = f"BT /F1 24 Tf 72 720 Td ({safe_text}) Tj ET".encode("latin-1")
    objects.append(
        b"5 0 obj\n<< /Length "
        + str(len(stream)).encode("ascii")
        + b" >>\nstream\n"
        + stream
        + b"\nendstream\nendobj\n"
    )

    data = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(data))
        data.extend(obj)

    xref_offset = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    data.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    path.write_bytes(data)


def read_docx_text(path: Path) -> str:
    document = Document(path)
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def test_python_files_compile() -> None:
    files = [
        "api_server.py",
        "main.py",
        "agent/intent_parser.py",
        "agent/orchestrator.py",
        "agent/document_editor.py",
        "agent/prompts.py",
        "agent/response_builder.py",
        "schemas/intent.py",
        "services/event_logger.py",
        "services/llm_client.py",
        "services/session_store.py",
        "scripts/analyze_events.py",
        "tools/file_validator.py",
        "tools/pdf_to_word_tool.py",
        "tools/word_edit_tool.py",
        "tools/word_to_pdf_tool.py",
    ]
    for file_name in files:
        py_compile.compile(str(PROJECT_ROOT / file_name), doraise=True)


def test_intent_schema_validation() -> None:
    intent = Intent(
        action="word_to_pdf",
        source_format="docx",
        target_format="pdf",
        question=None,
        output_filename="report.pdf",
    )
    assert_equal(intent.action, "word_to_pdf")
    assert_equal(intent.output_filename, "report.pdf")

    try:
        Intent(action="convert", source_format="docx", target_format="pdf")
    except ValidationError:
        return

    raise AssertionError("invalid action should raise ValidationError")


def test_llm_json_intent_parser() -> None:
    raw = """
```json
{
  "action": "word_to_pdf",
  "source_format": "docx",
  "target_format": "pdf",
  "question": null,
  "output_filename": "clean.pdf"
}
```
"""
    intent = parse_llm_intent(raw)
    assert_equal(intent.action, "word_to_pdf")
    assert_equal(intent.output_filename, "clean.pdf")

    unsupported_raw = """
{
  "action": "ask",
  "source_format": "docx",
  "target_format": "unknown",
  "question": null,
  "output_filename": null,
  "user_goal": "润色 Word 论文",
  "unsupported_reason": "当前版本没有文档润色工具，不能修改正文内容。",
  "suggested_next_step": "可以先将 Word 转成 PDF，或等待后续文档检查/润色功能。"
}
"""
    unsupported_intent = parse_llm_intent(unsupported_raw)
    assert_equal(unsupported_intent.action, "ask")
    assert_true("做不到" in (unsupported_intent.question or ""), "unsupported ask should get a report")
    assert_true(
        "润色" in (unsupported_intent.user_goal or ""),
        "unsupported intent should preserve user goal",
    )


def test_rule_based_intent_parser() -> None:
    with force_rule_based_intent_parser():
        intent = parse_intent("帮我把这个文件转成pdf", "uploads/report.docx")
        assert_equal(intent.action, "word_to_pdf")
        assert_equal(intent.target_format, "pdf")

        rename_intent = parse_intent(
            "帮我把这个文件的名字里的（1）去掉，然后转换成pdf",
            "uploads/ROM实验报告 (1).docx",
        )
        assert_equal(rename_intent.action, "word_to_pdf")
        assert_equal(rename_intent.output_filename, "ROM实验报告.pdf")

        mixed_edit_intent = parse_intent(
            "转换成pdf，删除最后一句话",
            "uploads/report.docx",
        )
        assert_equal(mixed_edit_intent.action, "edit_word_to_pdf")
        assert_equal(mixed_edit_intent.target_format, "pdf")

        ask_intent = parse_intent("帮我润色这篇文章", "uploads/report.docx")
        assert_equal(ask_intent.action, "edit_document")

        novel_intent = parse_intent("帮我给这个文档做一个封面", "uploads/report.docx")
        assert_equal(novel_intent.action, "ask")
        assert_true(
            novel_intent.unsupported_reason is not None,
            "novel unsupported request should return a report",
        )


def test_file_validator() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        docx_path = temp_path / "sample.docx"
        pdf_path = temp_path / "sample.pdf"
        txt_path = temp_path / "sample.txt"

        create_test_docx(docx_path)
        create_test_pdf(pdf_path)
        txt_path.write_text("hello", encoding="utf-8")

        assert_equal(validate_file(str(docx_path)), docx_path)
        validate_action_file_match("word_to_pdf", str(docx_path))
        validate_action_file_match("pdf_to_word", str(pdf_path))

        try:
            validate_file(str(txt_path))
        except ValueError:
            pass
        else:
            raise AssertionError("unsupported suffix should raise ValueError")

        try:
            validate_action_file_match("word_to_pdf", str(pdf_path))
        except ValueError:
            return

        raise AssertionError("action/file mismatch should raise ValueError")


def test_pdf_to_word_conversion_through_orchestrator() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        input_dir = temp_path / "uploads"
        output_dir = temp_path / "outputs"
        input_dir.mkdir()
        output_dir.mkdir()

        pdf_path = input_dir / "sample.pdf"
        create_test_pdf(pdf_path, "Hello PDF Agent")

        result = run_conversion(
            action="pdf_to_word",
            file_path=str(pdf_path),
            output_dir=str(output_dir),
            output_filename="converted.docx",
        )

        assert_true(result["success"], f"conversion should succeed: {result}")
        output_file = Path(result["output_file"])
        assert_true(output_file.exists(), "output docx should exist")
        assert_equal(output_file.name, "converted.docx")
        assert_true("Hello PDF Agent" in read_docx_text(output_file), "docx should contain extracted text")


def test_rule_based_word_text_edit() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        docx_path = temp_path / "sample.docx"
        output_dir = temp_path / "outputs"
        create_test_docx(docx_path, "第一句话。最后一句话。")

        edits, summary = build_delete_last_sentence_edits(str(docx_path))
        output_file = Path(
            apply_word_text_edits(
                input_word_path=str(docx_path),
                edits=edits,
                output_dir=str(output_dir),
                output_filename="edited.docx",
            )
        )

        assert_true(output_file.exists(), "edited docx should exist")
        assert_true("最后一句话" not in read_docx_text(output_file), "last sentence should be removed")
        assert_true("删除最后" in summary, "summary should describe edit")


def test_edit_document_through_orchestrator() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        docx_path = temp_path / "sample.docx"
        output_dir = temp_path / "outputs"
        create_test_docx(docx_path, "第一句话。最后一句话。")

        result = run_conversion(
            action="edit_document",
            file_path=str(docx_path),
            output_dir=str(output_dir),
            output_filename="edited.docx",
            user_text="删除最后一句话",
        )

        assert_true(result["success"], f"edit_document should succeed: {result}")
        output_file = Path(result["output_file"])
        assert_true("最后一句话" not in read_docx_text(output_file), "last sentence should be removed")
        assert_true(result.get("edit_summary") is not None, "edit summary should be returned")


def test_orchestrator_error_path() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        pdf_path = Path(temp_dir) / "sample.pdf"
        create_test_pdf(pdf_path)

        result = run_conversion(
            action="word_to_pdf",
            file_path=str(pdf_path),
            output_dir=str(Path(temp_dir) / "outputs"),
        )

        assert_equal(result["success"], False)
        assert_true(".docx" in result["error"], "error should mention expected docx")


def test_response_builder() -> None:
    intent = Intent(
        action="word_to_pdf",
        source_format="docx",
        target_format="pdf",
        question=None,
        output_filename="clean.pdf",
    )
    success_result = {
        "success": True,
        "output_file": "outputs/clean.pdf",
        "elapsed_seconds": 1.23,
    }
    error_result = {
        "success": False,
        "error": "这个 PDF 可能是扫描件或图片型 PDF，暂时无法提取文字",
        "elapsed_seconds": 0.5,
    }
    ask_intent = Intent(
        action="ask",
        source_format="docx",
        target_format="unknown",
        question="你想把它转成 PDF 还是 Word？",
    )

    assert_true("输出文件名" in build_understanding_message(intent), "understanding should mention output name")
    assert_true("clean.pdf" in build_success_message(intent, success_result), "success should mention output file")
    assert_true("OCR" in build_error_message(None, error_result), "scan error should suggest OCR")
    assert_true("PDF" in build_ask_message(ask_intent), "ask message should be shown")

    unsupported_intent = Intent(
        action="ask",
        source_format="docx",
        target_format="unknown",
        question=None,
        user_goal="制作文档封面",
        unsupported_reason="当前版本没有封面生成工具。",
        suggested_next_step="可以先做格式转换。",
    )
    unsupported_message = build_ask_message(unsupported_intent)
    assert_true("制作文档封面" in unsupported_message, "unsupported message should mention goal")
    assert_true("做不到" in unsupported_message, "unsupported message should explain unsupported status")


def test_event_logger() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        original_log_dir = event_logger.LOG_DIR
        original_event_log = event_logger.EVENT_LOG
        event_logger.LOG_DIR = Path(temp_dir)
        event_logger.EVENT_LOG = Path(temp_dir) / "events.jsonl"

        try:
            intent = Intent(
                action="pdf_to_word",
                source_format="pdf",
                target_format="docx",
                question=None,
            )
            result = {
                "success": True,
                "output_file": str(Path(temp_dir) / "output.docx"),
                "elapsed_seconds": 0.12,
                "error": None,
            }
            conversion_event = event_logger.log_conversion_event(
                intent,
                result,
                "input.pdf",
                "转成 Word",
            )
            feedback_event = event_logger.log_user_feedback(
                "满意",
                None,
                None,
                "",
                conversion_event,
            )

            lines = event_logger.EVENT_LOG.read_text(encoding="utf-8").splitlines()
            assert_equal(len(lines), 2)
            first = json.loads(lines[0])
            second = json.loads(lines[1])
            assert_equal(first["event_type"], "conversion")
            assert_true(first["event_id"].startswith("conversion_"), "conversion should have event id")
            assert_equal(second["event_type"], "user_feedback")
            assert_true(second["event_id"].startswith("feedback_"), "feedback should have event id")
            assert_equal(second["feedback_for_event_id"], first["event_id"])
            assert_equal(feedback_event["feedback_for_event_id"], conversion_event["event_id"])
        finally:
            event_logger.LOG_DIR = original_log_dir
            event_logger.EVENT_LOG = original_event_log


def test_conversion_event_used_ask() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        original_log_dir = event_logger.LOG_DIR
        original_event_log = event_logger.EVENT_LOG
        event_logger.LOG_DIR = Path(temp_dir)
        event_logger.EVENT_LOG = Path(temp_dir) / "events.jsonl"

        try:
            intent = Intent(
                action="word_to_pdf",
                source_format="docx",
                target_format="pdf",
                question=None,
            )
            result = {
                "success": True,
                "output_file": str(Path(temp_dir) / "output.pdf"),
                "elapsed_seconds": 0.1,
                "error": None,
            }

            default_event = event_logger.log_conversion_event(
                intent, result, "input.docx", "转成 PDF"
            )
            assert_equal(default_event["used_ask"], False, "default used_ask should be False")

            ask_event = event_logger.log_conversion_event(
                intent, result, "input.docx", "转成 PDF", used_ask=True
            )
            assert_equal(ask_event["used_ask"], True, "passed used_ask should be honored")
        finally:
            event_logger.LOG_DIR = original_log_dir
            event_logger.EVENT_LOG = original_event_log


def test_feedback_pairs_by_explicit_event_id() -> None:
    with tempfile.TemporaryDirectory() as temp_dir:
        original_log_dir = event_logger.LOG_DIR
        original_event_log = event_logger.EVENT_LOG
        event_logger.LOG_DIR = Path(temp_dir)
        event_logger.EVENT_LOG = Path(temp_dir) / "events.jsonl"

        try:
            feedback_event = event_logger.log_user_feedback(
                rating="不满意",
                issue_type="AI 理解错了",
                expected_action="word_to_pdf",
                comment="本来只想转格式",
                last_event=None,
                feedback_for_event_id="conversion_explicit_id",
            )
            assert_equal(
                feedback_event["feedback_for_event_id"],
                "conversion_explicit_id",
                "explicit feedback_for_event_id should win over last_event",
            )
        finally:
            event_logger.LOG_DIR = original_log_dir
            event_logger.EVENT_LOG = original_event_log


def test_intent_misclassification_rate() -> None:
    conversion_event = {
        "event_id": "conversion_1",
        "event_type": "conversion",
        "action": "edit_document",
        "success": True,
    }
    wrong_feedback = {
        "event_id": "feedback_1",
        "event_type": "user_feedback",
        "rating": "不满意",
        "expected_action": "word_to_pdf",
        "feedback_for_event_id": "conversion_1",
    }
    right_feedback = {
        "event_id": "feedback_2",
        "event_type": "user_feedback",
        "rating": "不满意",
        "expected_action": "edit_document",
        "feedback_for_event_id": "conversion_1",
    }

    summary = build_summary([conversion_event, wrong_feedback, right_feedback])
    misclassification = summary["intent_misclassification"]

    assert_equal(misclassification["judgeable_count"], 2, "both feedbacks are judgeable")
    assert_equal(misclassification["misclassified_count"], 1, "only the mismatched one counts")
    assert_equal(misclassification["misclassification_rate"], 0.5, "rate should be 1/2")


def test_document_editor_filters_non_substantive_edits() -> None:
    original_paragraphs = [
        {
            "paragraph_id": 1,
            "text": "    input           clk,        // 时钟信号",
        },
        {
            "paragraph_id": 2,
            "text": "寄存器堆用于暂存指令执行过程中的操作数和中间结果。",
        },
    ]
    raw_plan = {
        "summary": "对正文进行了润色。",
        "edits": [
            {
                "paragraph_id": 1,
                "new_text": "input           clk,        // 时钟信号",
            },
            {
                "paragraph_id": 2,
                "new_text": "寄存器堆主要用于临时保存指令执行过程中的操作数及中间结果。",
            },
        ],
    }

    plan = normalize_edit_plan(raw_plan, original_paragraphs)

    assert_equal(len(plan["edits"]), 1, "whitespace-only edit should be filtered")
    assert_equal(plan["edits"][0]["paragraph_id"], 2, "substantive natural-language edit should remain")


def test_document_editor_selects_natural_language_paragraphs() -> None:
    paragraphs = [
        {"paragraph_id": 1, "text": "    assign ra_data = (ra_addr == 5'd0) ? 32'd0 : regs[ra_addr];"},
        {"paragraph_id": 2, "text": "三、实验原理"},
        {"paragraph_id": 3, "text": "寄存器堆是 CPU 数据通路中的核心组成部分，用于暂存操作数和中间结果。"},
    ]

    selected = select_editable_paragraphs(paragraphs)

    assert_equal([item["paragraph_id"] for item in selected], [3])


def test_optional_word_to_pdf_conversion() -> None:
    if os.getenv("RUN_WORD_TO_PDF_TEST") != "1":
        raise SkipTest("set RUN_WORD_TO_PDF_TEST=1 to test docx2pdf with local Microsoft Word")

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        docx_path = temp_path / "sample.docx"
        output_dir = temp_path / "outputs"
        create_test_docx(docx_path)

        result = run_conversion(
            action="word_to_pdf",
            file_path=str(docx_path),
            output_dir=str(output_dir),
            output_filename="converted.pdf",
        )

        assert_true(result["success"], f"word_to_pdf should succeed: {result}")
        assert_true(Path(result["output_file"]).exists(), "output pdf should exist")


def main() -> int:
    runner = TestRunner()
    runner.run("python files compile", test_python_files_compile)
    runner.run("intent schema validation", test_intent_schema_validation)
    runner.run("llm json intent parser", test_llm_json_intent_parser)
    runner.run("rule based intent parser", test_rule_based_intent_parser)
    runner.run("file validator", test_file_validator)
    runner.run("pdf to word through orchestrator", test_pdf_to_word_conversion_through_orchestrator)
    runner.run("rule based word text edit", test_rule_based_word_text_edit)
    runner.run("edit document through orchestrator", test_edit_document_through_orchestrator)
    runner.run("orchestrator error path", test_orchestrator_error_path)
    runner.run("response builder", test_response_builder)
    runner.run("event logger", test_event_logger)
    runner.run("conversion event used_ask", test_conversion_event_used_ask)
    runner.run("feedback pairs by explicit event id", test_feedback_pairs_by_explicit_event_id)
    runner.run("intent misclassification rate", test_intent_misclassification_rate)
    runner.run("document editor filters non-substantive edits", test_document_editor_filters_non_substantive_edits)
    runner.run("document editor selects natural language paragraphs", test_document_editor_selects_natural_language_paragraphs)
    runner.run("optional word to pdf conversion", test_optional_word_to_pdf_conversion)
    return runner.summary()


if __name__ == "__main__":
    raise SystemExit(main())
