import json
import re
from pathlib import Path

from pydantic import ValidationError

from agent.prompts import INTENT_SYSTEM_PROMPT, build_intent_user_prompt
from schemas.intent import Intent
from services.llm_client import LLMConfigError, call_llm


def parse_intent(user_text: str, file_path: str) -> Intent:
    file_format = get_file_format(file_path)
    file_name = Path(file_path).name
    cleaned_text = user_text.strip()

    if not cleaned_text:
        return Intent(
            action="ask",
            source_format=file_format,
            target_format="unknown",
            question="你想把这个文件转成 PDF 还是 Word？",
        )

    try:
        raw_content = call_llm(
            system_prompt=INTENT_SYSTEM_PROMPT,
            user_prompt=build_intent_user_prompt(cleaned_text, file_format, file_name),
        )
        return parse_llm_intent(raw_content)
    except (LLMConfigError, RuntimeError, ValidationError, json.JSONDecodeError):
        return parse_intent_by_rules(cleaned_text, file_format, file_name)


def parse_llm_intent(raw_content: str) -> Intent:
    json_text = extract_json_text(raw_content)
    data = json.loads(json_text)
    intent = Intent(**data)

    if intent.action == "ask":
        return ensure_ask_message(intent)

    return intent


def extract_json_text(raw_content: str) -> str:
    text = raw_content.strip()

    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.startswith("json"):
            text = text[4:].strip()

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1 or end < start:
        raise json.JSONDecodeError("模型输出中没有 JSON 对象", text, 0)

    return text[start : end + 1]


def get_file_format(file_path: str) -> str:
    suffix = Path(file_path).suffix.lower()

    if suffix == ".docx":
        return "docx"

    if suffix == ".pdf":
        return "pdf"

    return "unknown"


def parse_intent_by_rules(user_text: str, file_format: str, file_name: str) -> Intent:
    text = user_text.lower()
    wants_pdf = wants_pdf_output(text)
    wants_word = wants_word_output(text)

    if is_text_level_edit_request(user_text):
        if file_format == "docx":
            action = "edit_word_to_pdf" if wants_pdf else "edit_document"
            target_format = "pdf" if wants_pdf else "docx"
            target_suffix = ".pdf" if wants_pdf else ".docx"
            return Intent(
                action=action,
                source_format="docx",
                target_format=target_format,
                question=None,
                output_filename=infer_output_filename(user_text, file_name, target_suffix),
                user_goal=infer_user_goal(user_text),
                suggested_next_step="我会进行文本级编辑；复杂排版、图片、表格等不保证完整保留。",
            )

        return build_unsupported_intent(
            file_format=file_format,
            user_goal=infer_user_goal(user_text),
            unsupported_reason="当前版本只支持 Word(.docx) 的正文文本级编辑，暂不支持直接编辑 PDF 正文。",
            suggested_next_step="你可以先把 PDF 转成 Word，再上传 Word 文档进行编辑。",
        )

    unsupported_keywords = [
        "合并",
        "检查",
        "摘要",
        "总结",
        "提纲",
        "ocr",
        "扫描",
        "批量",
    ]
    if any(keyword in text for keyword in unsupported_keywords):
        return build_unsupported_intent(
            file_format=file_format,
            user_goal=infer_user_goal(user_text),
            unsupported_reason="当前版本没有对应工具，暂时只支持 Word/PDF 单文件互转。",
            suggested_next_step="你可以选择把 Word 转成 PDF，或把 PDF 转成 Word。",
        )

    if file_format == "docx" and wants_pdf:
        return Intent(
            action="word_to_pdf",
            source_format="docx",
            target_format="pdf",
            question=None,
            output_filename=infer_output_filename(user_text, file_name, ".pdf"),
        )

    if file_format == "pdf" and wants_word:
        return Intent(
            action="pdf_to_word",
            source_format="pdf",
            target_format="docx",
            question=None,
            output_filename=infer_output_filename(user_text, file_name, ".docx"),
        )

    if is_vague_conversion_request(text):
        return Intent(
            action="ask",
            source_format=file_format,
            target_format="unknown",
            question="你想把这个文件转成 PDF 还是 Word？",
            user_goal="格式转换，但目标格式不明确",
            suggested_next_step="请补充目标格式，例如“转成 PDF”或“转成 Word”。",
        )

    return build_unsupported_intent(
        file_format=file_format,
        user_goal=infer_user_goal(user_text),
        unsupported_reason="当前版本没有识别到可执行的 Word/PDF 单文件互转任务，也没有对应工具处理这个新需求。",
        suggested_next_step="你可以改成明确的格式转换需求，例如“帮我转成 PDF”或“把这个 PDF 转成 Word”。",
    )


def ensure_ask_message(intent: Intent) -> Intent:
    if intent.question:
        return intent

    if intent.unsupported_reason:
        intent.question = build_unsupported_report(
            user_goal=intent.user_goal or "这个文档处理需求",
            unsupported_reason=intent.unsupported_reason,
            suggested_next_step=intent.suggested_next_step
            or "你可以先使用当前支持的 Word/PDF 单文件互转功能。",
        )
        return intent

    intent.question = "我还不能确定你的目标。你想把这个文件转成 PDF 还是 Word？"
    return intent


def build_unsupported_intent(
    file_format: str,
    user_goal: str,
    unsupported_reason: str,
    suggested_next_step: str,
) -> Intent:
    return Intent(
        action="ask",
        source_format=file_format,
        target_format="unknown",
        question=build_unsupported_report(
            user_goal=user_goal,
            unsupported_reason=unsupported_reason,
            suggested_next_step=suggested_next_step,
        ),
        user_goal=user_goal,
        unsupported_reason=unsupported_reason,
        suggested_next_step=suggested_next_step,
    )


def build_unsupported_report(
    user_goal: str,
    unsupported_reason: str,
    suggested_next_step: str,
) -> str:
    return (
        f"我理解你的需求是：{user_goal}。"
        f"当前版本暂时做不到：{unsupported_reason}"
        f"建议下一步：{suggested_next_step}"
    )


def is_vague_conversion_request(text: str) -> bool:
    vague_words = ["处理", "转换", "转一下", "弄一下", "帮我弄", "改一下"]
    return any(word in text for word in vague_words)


def infer_user_goal(user_text: str) -> str:
    text = user_text.strip()
    if not text:
        return "未明确说明的文档处理需求"

    return text[:60]


def wants_pdf_output(text: str) -> bool:
    return "pdf" in text or "转成pdf" in text or "变成pdf" in text


def wants_word_output(text: str) -> bool:
    return (
        "word" in text
        or "docx" in text
        or "转成word" in text
        or "变成word" in text
        or "可编辑" in text
    )


def is_text_level_edit_request(user_text: str) -> bool:
    text = user_text.lower()
    filename_related = any(
        keyword in text
        for keyword in ["名字", "文件名", "重命名", "改名", "后缀名"]
    )
    if filename_related:
        return False

    direct_phrases = [
        "删除最后",
        "删掉最后",
        "去掉最后",
        "删除第",
        "删掉第",
        "删除一句",
        "删掉一句",
        "删除一段",
        "删掉一段",
        "删除段落",
        "删掉段落",
        "删除正文",
        "删掉正文",
        "修改正文",
        "编辑正文",
        "修改内容",
        "编辑内容",
        "改正文",
        "改文章",
        "改论文",
        "调整段落",
        "润色",
        "改写",
        "优化表达",
        "优化语言",
        "降低口语化",
        "更正式",
        "翻译",
    ]
    if any(phrase in text for phrase in direct_phrases):
        return True

    edit_actions = ["删除", "删掉", "去掉", "修改", "编辑", "改写", "调整", "润色", "优化", "翻译"]
    content_targets = ["句", "段", "正文", "内容", "文章", "论文", "标题", "摘要"]
    return any(action in text for action in edit_actions) and any(
        target in text for target in content_targets
    )


def infer_output_filename(user_text: str, file_name: str, target_suffix: str) -> str | None:
    text = user_text.lower()
    stem = Path(file_name).stem

    wants_rename = any(
        keyword in text
        for keyword in ["名字", "文件名", "重命名", "改名", "去掉", "删除", "移除"]
    )
    if not wants_rename:
        return None

    new_stem = stem

    if "（1）" in user_text or "(1)" in user_text or "去掉" in user_text:
        new_stem = re.sub(r"\s*[\(（]\s*1\s*[\)）]\s*", "", new_stem).strip()

    if not new_stem or new_stem == stem:
        return None

    return f"{new_stem}{target_suffix}"
