from pathlib import Path


MAX_FILE_MB = 20
SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


def validate_file(file_path: str, max_file_mb: int = MAX_FILE_MB) -> Path:
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"文件不存在：{path}")

    if not path.is_file():
        raise ValueError(f"这不是一个文件：{path}")

    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("仅支持 Word(.docx) 和 PDF(.pdf) 文件")

    if path.stat().st_size == 0:
        raise ValueError("文件内容为空，请检查后重新上传")

    max_bytes = max_file_mb * 1024 * 1024
    if path.stat().st_size > max_bytes:
        raise ValueError(f"文件过大，当前仅支持 {max_file_mb}MB 以内的文件")

    return path


def validate_action_file_match(action: str, file_path: str) -> None:
    if action not in {"pdf_to_word", "word_to_pdf", "edit_document", "edit_word_to_pdf"}:
        raise ValueError("不支持的操作类型")
    
    path = Path(file_path)
    suffix = path.suffix.lower()

    if action == "pdf_to_word" and suffix != ".pdf":
        raise ValueError("PDF 转 Word 需要上传 .pdf 文件")

    if action == "word_to_pdf" and suffix != ".docx":
        raise ValueError("Word 转 PDF 需要上传 .docx 文件")

    if action == "edit_document" and suffix != ".docx":
        raise ValueError("文本级编辑需要上传 .docx 文件")

    if action == "edit_word_to_pdf" and suffix != ".docx":
        raise ValueError("编辑后转 PDF 需要上传 .docx 文件")
