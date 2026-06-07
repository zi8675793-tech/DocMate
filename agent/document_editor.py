import json
import re
from pathlib import Path

from services.llm_client import LLMConfigError, call_llm
from tools.word_edit_tool import (
    apply_word_text_edits,
    build_delete_last_sentence_edits,
    extract_word_paragraphs,
)


EDIT_SYSTEM_PROMPT = """
你是一个 Word 文档文本级编辑助手。

你只负责根据用户要求修改正文文本，不处理图片、表格、页眉页脚、脚注、目录、封面、水印等复杂结构。
输入会给你若干段落，每个段落有 paragraph_id 和 text。
你必须只返回需要修改的段落，不需要修改的段落不要返回。

输出要求：
- 只能输出 JSON
- 不要输出 Markdown
- 不要解释原因
- 不要添加多余字段
- 不要返回仅改变空格、缩进、换行或标点间距的修改
- 润色/改写时必须对自然语言表达做实质优化，但不能改变事实、数据、实验结论和专业术语
- 不要修改代码、公式、信号名、文件路径、命令行、表格编号、章节编号

JSON 格式：
{
  "summary": "用一句话说明你做了什么",
  "edits": [
    {
      "paragraph_id": 0,
      "new_text": "修改后的段落文本"
    }
  ]
}

注意：
- 如果要删除某一句话，请只返回该句所在段落的新文本。
- 如果要删除整个段落，new_text 返回空字符串。
- 不要改变 paragraph_id。
""".strip()


def edit_word_document(
    input_word_path: str,
    user_request: str,
    output_dir: str = "outputs",
    output_filename: str | None = None,
) -> dict:
    if is_delete_last_sentence_request(user_request):
        edit_plan = build_rule_based_edit_plan(input_word_path, user_request)
    else:
        try:
            edit_plan = build_llm_edit_plan(input_word_path, user_request)
        except LLMConfigError:
            edit_plan = build_rule_based_edit_plan(input_word_path, user_request)

    if not edit_plan["edits"]:
        raise ValueError("没有生成任何可应用的文本修改")

    output_file = apply_word_text_edits(
        input_word_path=input_word_path,
        edits=edit_plan["edits"],
        output_dir=output_dir,
        output_filename=output_filename,
    )

    return {
        "output_file": output_file,
        "edit_summary": edit_plan["summary"],
        "edit_count": len(edit_plan["edits"]),
    }


def build_llm_edit_plan(input_word_path: str, user_request: str) -> dict:
    paragraphs = extract_word_paragraphs(input_word_path)

    if not paragraphs:
        raise ValueError("文档没有可编辑的正文段落")

    editable_paragraphs = select_editable_paragraphs(paragraphs)

    if not editable_paragraphs:
        raise ValueError("没有识别到适合润色的自然语言正文段落")

    user_prompt = json.dumps(
        {
            "file_name": Path(input_word_path).name,
            "user_request": user_request,
            "paragraphs": editable_paragraphs,
        },
        ensure_ascii=False,
    )
    raw_content = call_llm(EDIT_SYSTEM_PROMPT, user_prompt)
    data = json.loads(extract_json_text(raw_content))

    return normalize_edit_plan(data, paragraphs)


def build_rule_based_edit_plan(input_word_path: str, user_request: str) -> dict:
    if is_delete_last_sentence_request(user_request):
        edits, summary = build_delete_last_sentence_edits(input_word_path)
        return {
            "summary": summary,
            "edits": edits,
        }

    raise LLMConfigError("未配置 AI Key，无法执行复杂正文编辑")


def normalize_edit_plan(data: dict, original_paragraphs: list[dict] | None = None) -> dict:
    summary = str(data.get("summary") or "已按要求完成文本级编辑。")
    edits = data.get("edits") or []

    if not isinstance(edits, list):
        raise ValueError("模型返回的 edits 不是列表")

    original_by_id = {
        int(paragraph["paragraph_id"]): str(paragraph.get("text", ""))
        for paragraph in (original_paragraphs or [])
    }
    normalized_edits = []
    for edit in edits:
        if not isinstance(edit, dict):
            continue

        if "paragraph_id" not in edit:
            continue

        paragraph_id = int(edit["paragraph_id"])
        new_text = str(edit.get("new_text", ""))
        original_text = original_by_id.get(paragraph_id)

        if original_text is not None and not is_substantive_text_change(original_text, new_text):
            continue

        normalized_edits.append(
            {
                "paragraph_id": paragraph_id,
                "new_text": new_text,
            }
        )

    return {
        "summary": summary,
        "edits": normalized_edits,
    }


def select_editable_paragraphs(paragraphs: list[dict]) -> list[dict]:
    return [
        paragraph
        for paragraph in paragraphs
        if is_natural_language_paragraph(str(paragraph.get("text", "")))
    ]


def is_natural_language_paragraph(text: str) -> bool:
    stripped = text.strip()

    if len(stripped) < 12:
        return False

    if is_code_like_text(stripped):
        return False

    if is_heading_like_text(stripped):
        return False

    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", stripped))
    has_sentence_mark = bool(re.search(r"[。！？；，、]", stripped))

    return chinese_chars >= 8 and has_sentence_mark


def is_code_like_text(text: str) -> bool:
    code_prefixes = (
        "input ",
        "output ",
        "wire ",
        "reg ",
        "assign ",
        "module ",
        "endmodule",
        "always",
        "begin",
        "end",
        "if ",
        "else",
        "for ",
        "initial",
        "`timescale",
        "//",
    )
    lowered = text.lower().strip()

    if lowered.startswith(code_prefixes):
        return True

    code_tokens = ["<=", "==", "!=", "&&", "||", "5'd", "32'd", "[31:0]", "[4:0]", ";"]
    if sum(token in lowered for token in code_tokens) >= 2:
        return True

    ascii_chars = len(re.findall(r"[A-Za-z0-9_\\[\\]{}();:=<>`'./+-]", text))
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    if ascii_chars > 20 and ascii_chars > chinese_chars * 3:
        return True

    return False


def is_heading_like_text(text: str) -> bool:
    stripped = text.strip()
    return bool(
        re.fullmatch(r"[一二三四五六七八九十]+、.{0,18}", stripped)
        or re.fullmatch(r"\d+(\.\d+)*\s+.{0,24}", stripped)
    )


def is_substantive_text_change(original_text: str, new_text: str) -> bool:
    if original_text == new_text:
        return False

    def compact(value: str) -> str:
        return re.sub(r"\s+", "", value)

    return compact(original_text) != compact(new_text)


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


def is_delete_last_sentence_request(user_request: str) -> bool:
    text = user_request.lower()
    phrases = ["删除最后一句", "删掉最后一句", "去掉最后一句", "删除最后一句话", "删掉最后一句话"]
    return any(phrase in text for phrase in phrases)
