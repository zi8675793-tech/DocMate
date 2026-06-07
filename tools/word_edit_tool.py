import re
from pathlib import Path
from shutil import copyfile

from docx import Document


def extract_word_paragraphs(input_word_path: str) -> list[dict]:
    document = Document(input_word_path)
    paragraphs = []

    for index, paragraph in enumerate(document.paragraphs):
        text = paragraph.text.strip()
        if text:
            paragraphs.append(
                {
                    "paragraph_id": index,
                    "text": text,
                }
            )

    return paragraphs


def apply_word_text_edits(
    input_word_path: str,
    edits: list[dict],
    output_dir: str = "outputs",
    output_filename: str | None = None,
) -> str:
    input_path = Path(input_word_path)

    if not input_path.exists():
        raise FileNotFoundError(f"文件不存在：{input_path}")

    if input_path.suffix.lower() != ".docx":
        raise ValueError("文本级编辑当前只支持 .docx 文件")

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    output_file = build_output_file(input_path, output_path, output_filename)

    copyfile(input_path, output_file)
    document = Document(output_file)

    for edit in edits:
        paragraph_id = int(edit["paragraph_id"])
        new_text = str(edit.get("new_text", ""))

        if paragraph_id < 0 or paragraph_id >= len(document.paragraphs):
            raise ValueError(f"段落编号不存在：{paragraph_id}")

        document.paragraphs[paragraph_id].text = new_text

    document.save(output_file)
    return str(output_file)


def build_output_file(input_path: Path, output_path: Path, output_filename: str | None) -> Path:
    if not output_filename:
        return output_path / f"edited_{input_path.stem}.docx"

    safe_name = Path(output_filename).name
    if not safe_name.lower().endswith(".docx"):
        safe_name = f"{Path(safe_name).stem}.docx"

    return output_path / safe_name


def build_delete_last_sentence_edits(input_word_path: str) -> tuple[list[dict], str]:
    paragraphs = extract_word_paragraphs(input_word_path)

    if not paragraphs:
        raise ValueError("文档没有可编辑的正文段落")

    last_paragraph = paragraphs[-1]
    original_text = last_paragraph["text"]
    new_text = remove_last_sentence(original_text)

    if new_text == original_text:
        raise ValueError("没有识别到可删除的最后一句话")

    return (
        [
            {
                "paragraph_id": last_paragraph["paragraph_id"],
                "new_text": new_text,
            }
        ],
        "已删除最后一个非空段落中的最后一句话。",
    )


def remove_last_sentence(text: str) -> str:
    stripped = text.rstrip()
    matches = list(re.finditer(r"[^。！？.!?]+[。！？.!?]?", stripped))

    if len(matches) <= 1:
        return ""

    return stripped[: matches[-1].start()].rstrip()
