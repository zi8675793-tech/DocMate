from pathlib import Path

from schemas.intent import Intent


ACTION_LABELS = {
    "word_to_pdf": "将 Word 转换为 PDF",
    "pdf_to_word": "将 PDF 转换为 Word",
    "edit_document": "文本级编辑 Word 文档",
    "edit_word_to_pdf": "文本级编辑 Word 文档并转换为 PDF",
}


def build_understanding_message(intent: Intent) -> str:
    if intent.action == "ask":
        return "我还需要再确认一下你的需求。"

    action_label = ACTION_LABELS.get(intent.action, "处理文档")
    message = f"我理解你的需求是：{action_label}。"

    output_filename = get_output_filename(intent)
    if output_filename:
        message += f" 输出文件名会使用：{output_filename}。"

    return message


def build_ask_message(intent: Intent) -> str:
    unsupported_reason = get_optional_field(intent, "unsupported_reason")
    if unsupported_reason:
        user_goal = get_optional_field(intent, "user_goal") or "这个文档处理需求"
        suggested_next_step = (
            get_optional_field(intent, "suggested_next_step")
            or "你可以先使用当前支持的 Word/PDF 单文件互转功能。"
        )
        return (
            f"我理解你的需求是：{user_goal}\n\n"
            f"当前版本暂时做不到：{unsupported_reason}\n\n"
            f"建议下一步：{suggested_next_step}"
        )

    return intent.question or "你想把这个文件转成 PDF 还是 Word？"


def build_success_message(intent: Intent, result: dict) -> str:
    output_file = Path(result["output_file"]).name
    action_label = ACTION_LABELS.get(intent.action, "文档处理")
    message = f"{action_label}已完成，生成文件：{output_file}。"

    if result.get("edit_summary"):
        message += f" 编辑摘要：{result['edit_summary']}"

    if get_output_filename(intent):
        message += " 我也按你的要求调整了输出文件名。"

    return message


def build_error_message(intent: Intent | None, result: dict) -> str:
    error = result.get("error") or "未知错误"
    suggestion = build_error_suggestion(error)

    if intent is None:
        return f"处理没有完成。原因：{error}。{suggestion}"

    action_label = ACTION_LABELS.get(intent.action, "文档处理")
    return f"{action_label}没有完成。原因：{error}。{suggestion}"


def build_error_suggestion(error: str) -> str:
    if "扫描件" in error or "图片型" in error or "无法提取文字" in error:
        return "建议上传文字版 PDF；扫描件 OCR 可以作为后续功能扩展。"

    if "文件不存在" in error:
        return "请重新上传文件后再试。"

    if "文件为空" in error or "内容为空" in error:
        return "请检查文件是否正常导出，或换一个文件再试。"

    if "只支持" in error or "需要上传" in error:
        return "请确认文件格式和转换目标匹配。"

    if "过大" in error:
        return "请换一个更小的文件，或后续加入大文件处理能力。"

    return "你可以重试一次；如果仍失败，建议更换文件再试。"


def get_output_filename(intent: Intent) -> str | None:
    return getattr(intent, "output_filename", None)


def get_optional_field(intent: Intent, field_name: str) -> str | None:
    return getattr(intent, field_name, None)
