import argparse
from pathlib import Path

from agent.intent_parser import parse_intent
from agent.orchestrator import run_conversion
from schemas.intent import Intent
from services.event_logger import (
    log_ask_event,
    log_conversion_event,
    log_user_feedback,
)


BASE_DIR = Path(__file__).resolve().parent
ACTION_CHOICES = ["word_to_pdf", "pdf_to_word", "edit_document", "edit_word_to_pdf"]
EXPECTED_ACTION_CHOICES = ACTION_CHOICES + ["ask", "new_feature"]


def resolve_project_path(path_text: str) -> Path:
    path = Path(path_text)
    if path.is_absolute():
        return path
    return BASE_DIR / path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="本地 Word/PDF 格式转换命令行工具",
    )
    parser.add_argument(
        "--action",
        choices=ACTION_CHOICES,
        help="动作：word_to_pdf、pdf_to_word、edit_document 或 edit_word_to_pdf；不填时用 --text 自动识别",
    )
    parser.add_argument(
        "--file",
        help="输入文件路径，例如 uploads/test.docx 或 uploads/test.pdf",
    )
    parser.add_argument(
        "--output-dir",
        default="outputs",
        help="输出目录，默认 outputs",
    )
    parser.add_argument(
        "--output-filename",
        default=None,
        help="输出文件名，例如 report.pdf 或 report.docx",
    )
    parser.add_argument(
        "--text",
        default=None,
        help="正文编辑需求，例如“删除最后一句话”",
    )
    parser.add_argument(
        "--feedback-for-event-id",
        default=None,
        help="只记录反馈时填写：这条反馈对应的 conversion/ask 事件 ID",
    )
    parser.add_argument(
        "--rating",
        choices=["满意", "不满意"],
        default=None,
        help="记录本次处理反馈",
    )
    parser.add_argument(
        "--issue-type",
        default=None,
        help="不满意时的主要问题，例如：AI 理解错了、转换失败、排版效果不好",
    )
    parser.add_argument(
        "--expected-action",
        choices=EXPECTED_ACTION_CHOICES,
        default=None,
        help="不满意时用户原本期待的动作",
    )
    parser.add_argument(
        "--comment",
        default="",
        help="反馈补充说明",
    )
    return parser


def get_file_format(file_path: Path) -> str:
    suffix = file_path.suffix.lower()

    if suffix == ".docx":
        return "docx"

    if suffix == ".pdf":
        return "pdf"

    return "unknown"


def build_manual_intent(
    action: str,
    input_file: Path,
    output_filename: str | None,
    user_text: str | None,
) -> Intent:
    target_formats = {
        "word_to_pdf": "pdf",
        "pdf_to_word": "docx",
        "edit_document": "docx",
        "edit_word_to_pdf": "pdf",
    }

    return Intent(
        action=action,
        source_format=get_file_format(input_file),
        target_format=target_formats[action],
        question=None,
        output_filename=output_filename,
        user_goal=(user_text or f"命令行手动执行 {action}")[:60],
    )


def record_feedback_only(args: argparse.Namespace) -> int:
    if not args.rating:
        raise ValueError("只记录反馈时必须提供 --rating")

    feedback_event = log_user_feedback(
        rating=args.rating,
        issue_type=args.issue_type,
        expected_action=args.expected_action,
        comment=args.comment,
        last_event=None,
        feedback_for_event_id=args.feedback_for_event_id,
    )
    print("反馈已记录")
    print(f"反馈事件ID：{feedback_event['event_id']}")
    print(f"反馈对应事件ID：{feedback_event['feedback_for_event_id']}")
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.feedback_for_event_id and not args.file and not args.action:
        try:
            return record_feedback_only(args)
        except ValueError as error:
            parser.error(str(error))

    if args.feedback_for_event_id and (args.file or args.action):
        parser.error("--feedback-for-event-id 是反馈单独记录模式，不要同时传 --file 或 --action")

    if not args.file:
        parser.error("请提供 --file，或使用 --feedback-for-event-id 单独记录反馈")

    input_file = resolve_project_path(args.file)
    output_dir = resolve_project_path(args.output_dir)

    if args.action:
        intent = build_manual_intent(
            action=args.action,
            input_file=input_file,
            output_filename=args.output_filename,
            user_text=args.text,
        )
    else:
        if not args.text:
            parser.error("没有提供 --action 时，必须提供 --text 让 Agent 识别意图")

        intent = parse_intent(args.text, str(input_file))

    if intent.action == "ask":
        ask_event = log_ask_event(intent, str(input_file), args.text or "")
        print("需要澄清或当前暂不支持")
        print(f"问题：{intent.question}")
        print(f"事件ID：{ask_event['event_id']}")
        if args.rating:
            feedback_event = log_user_feedback(
                rating=args.rating,
                issue_type=args.issue_type,
                expected_action=args.expected_action,
                comment=args.comment,
                last_event=ask_event,
            )
            print(f"反馈事件ID：{feedback_event['event_id']}")
        return 0

    result = run_conversion(
        action=intent.action,
        file_path=str(input_file),
        output_dir=str(output_dir),
        output_filename=args.output_filename or intent.output_filename,
        user_text=args.text,
    )
    conversion_event = log_conversion_event(intent, result, str(input_file), args.text or "")

    if result["success"]:
        print("转换成功")
        print(f"输入文件：{result['input_file']}")
        print(f"输出文件：{result['output_file']}")
        print(f"耗时：{result['elapsed_seconds']} 秒")
        print(f"事件ID：{conversion_event['event_id']}")
        if args.rating:
            feedback_event = log_user_feedback(
                rating=args.rating,
                issue_type=args.issue_type,
                expected_action=args.expected_action,
                comment=args.comment,
                last_event=conversion_event,
            )
            print(f"反馈事件ID：{feedback_event['event_id']}")
        return 0

    print("转换失败")
    print(f"输入文件：{result['input_file']}")
    print(f"错误原因：{result['error']}")
    print(f"耗时：{result['elapsed_seconds']} 秒")
    print(f"事件ID：{conversion_event['event_id']}")
    if args.rating:
        feedback_event = log_user_feedback(
            rating=args.rating,
            issue_type=args.issue_type,
            expected_action=args.expected_action,
            comment=args.comment,
            last_event=conversion_event,
        )
        print(f"反馈事件ID：{feedback_event['event_id']}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
