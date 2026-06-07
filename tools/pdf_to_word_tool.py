from pathlib import Path

import pdfplumber
from docx import Document

def build_output_file(input_path: Path, output_path: Path, output_filename: str | None) -> Path:
    if not output_filename:
        return output_path / f"{input_path.stem}.docx"

    safe_name = Path(output_filename).name
    if not safe_name.lower().endswith(".docx"):
        safe_name = f"{Path(safe_name).stem}.docx"

    return output_path / safe_name


def pdf_to_word(
    input_pdf_path: str,
    output_dir: str = "outputs",
    output_filename: str | None = None,
) -> str:
    input_path=Path(input_pdf_path)

    if not input_path.exists():
        raise FileNotFoundError(f"文件不存在：{input_path}")
    if input_path.suffix.lower() !=".pdf":
        raise ValueError(f"只支持pdf文件")
    if input_path.stat().st_size==0:
        raise ValueError("文件为空")
    
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    output_file = build_output_file(input_path, output_path, output_filename)

    document = Document()
    has_text = False

    with pdfplumber.open(input_path) as pdf:
        for page_index,page in enumerate(pdf.pages,start=1):
            text=page.extract_text()

            if text and text.strip():
                has_text=True
                document.add_paragraph(f"第{page_index}页")#
                document.add_paragraph(text)#
                document.add_paragraph("")#感觉这部分有待提高

    if not has_text:
        raise ValueError("这个 PDF 可能是扫描件或图片型 PDF，暂时无法提取文字")
    
    document.save(output_file)
    return str(output_file)
