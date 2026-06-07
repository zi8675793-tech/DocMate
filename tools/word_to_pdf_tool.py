from pathlib import Path

import pythoncom
from docx2pdf import convert

def build_output_file(input_path: Path, output_path: Path, output_filename: str | None) -> Path:
    if not output_filename:
        return output_path / f"{input_path.stem}.pdf"

    safe_name = Path(output_filename).name
    if not safe_name.lower().endswith(".pdf"):
        safe_name = f"{Path(safe_name).stem}.pdf"

    return output_path / safe_name


def word_to_pdf(
    input_word_path: str,
    output_dir: str = "outputs",
    output_filename: str | None = None,
) -> str:
    input_path=Path(input_word_path)

    if not input_path.exists():
        raise FileNotFoundError(f"文件不存在：{input_path}")
    if input_path.suffix.lower()!=".docx":
        raise ValueError("只支持 .docx 文件")
    if input_path.stat().st_size==0:
        raise ValueError("文件为空")
    
    output_path=Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    
    output_file = build_output_file(input_path, output_path, output_filename)

    if output_file.exists():
        output_file.unlink()

    pythoncom.CoInitialize()
    try:
        convert(str(input_path), str(output_file))
    finally:
        pythoncom.CoUninitialize()

    return str(output_file)
