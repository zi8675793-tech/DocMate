"""
PDF → Word 转换工具。

基于 pdfplumber + python-docx 实现，在保持接口兼容的前提下，
对输出 .docx 的排版质量做了以下改进：

1. 段落结构还原 — 按换行符 + 句末标点智能拆分段落
2. 字符级格式保留 — 字号、加粗、字体名称映射到 docx run
3. 表格提取与重建 — 检测表格区域并转为 Word 原生表格
4. 页眉 / 页脚分离 — 基于页面区域比例分离，写入 section header/footer
5. Word 原生分页符 — page_break 替代文字"第N页"
6. 文档级别样式 — 默认中文/英文字体、页边距、行距
7. 文本流优化 — 智能合并被 pdfplumber 拆断的行
"""

from __future__ import annotations

from pathlib import Path
from statistics import mean
from typing import Any

import pdfplumber
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.table import Table

# ---------------------------------------------------------------------------
# 全局常量
# ---------------------------------------------------------------------------

# 页眉 / 页脚区域比例（相对于页面高度）
HEADER_RATIO = 0.15
FOOTER_RATIO = 0.15

# 字号范围（pt）
MIN_FONT_SIZE = 6
MAX_FONT_SIZE = 72
DEFAULT_FONT_SIZE = Pt(12)

# 一个字体内如果有这些子串，视为加粗
BOLD_KEYWORDS = ("bold", "粗体", "heavy", "black", "w7", "w8", "w9")

# 页面默认尺寸（A4，单位 pt）
A4_WIDTH_PT = 595.0
A4_HEIGHT_PT = 842.0

# ---------------------------------------------------------------------------
# 公共入口（签名与旧版完全兼容）
# ---------------------------------------------------------------------------


def build_output_file(
    input_path: Path,
    output_path: Path,
    output_filename: str | None,
) -> Path:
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
    """将 PDF 转换为 Word，保留段落结构、表格和字符格式。"""
    input_path = Path(input_pdf_path)

    # ── 输入校验 ──────────────────────────────────────────────
    if not input_path.exists():
        raise FileNotFoundError(f"文件不存在：{input_path}")
    if input_path.suffix.lower() != ".pdf":
        raise ValueError("只支持 pdf 文件")
    if input_path.stat().st_size == 0:
        raise ValueError("文件为空")

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    output_file = build_output_file(input_path, output_path, output_filename)

    # ── 核心转换 ──────────────────────────────────────────────
    document = _create_styled_document()
    has_content = False
    is_first_page = True

    try:
        with pdfplumber.open(input_path) as pdf:
            if not pdf.pages:
                raise ValueError("PDF 中没有页面")

            # 以第一页高度作为整份文档的参考（用于页眉/页脚切分）
            ref_height = float(pdf.pages[0].height) if pdf.pages[0].height else A4_HEIGHT_PT

            for page_index, page in enumerate(pdf.pages, start=1):
                if not is_first_page:
                    document.add_page_break()
                is_first_page = False

                page_content = _process_page(page, ref_height, page_index)

                # 写入段落
                for para in page_content["paragraphs"]:
                    if para["text"].strip():
                        has_content = True
                        _write_styled_paragraph(document, para)

                # 写入表格
                for table_data in page_content["tables"]:
                    if table_data["cells"]:
                        has_content = True
                        _write_table(document, table_data)

                # 仅用第一页的页眉页脚写入 section（python-docx section 级别限制）
                if page_index == 1:
                    _write_header_footer(
                        document,
                        page_content.get("header_text"),
                        page_content.get("footer_text"),
                    )

    except Exception:
        raise

    if not has_content:
        raise ValueError("这个 PDF 可能是扫描件或图片型 PDF，暂时无法提取文字")

    document.save(str(output_file))
    return str(output_file)


# ---------------------------------------------------------------------------
# 文档样式
# ---------------------------------------------------------------------------


def _create_styled_document() -> Document:
    """创建带有合理中文排版默认值的 Document。"""
    doc = Document()

    # ── 页面设置（第一节） ──────────────────────────────────
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.18)
    section.right_margin = Cm(3.18)

    # ── 默认段落样式 ────────────────────────────────────────
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Times New Roman"
    font.size = DEFAULT_FONT_SIZE
    # 设置中文字体回退
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    pf = style.paragraph_format
    pf.space_before = Pt(0)
    pf.space_after = Pt(6)
    pf.line_spacing = 1.15

    return doc


# ---------------------------------------------------------------------------
# 单页处理
# ---------------------------------------------------------------------------

_PageContent = dict[str, Any]  # {paragraphs, tables, header_text, footer_text}


def _process_page(page: pdfplumber.page.Page, ref_height: float, page_index: int) -> _PageContent:
    """提取单页的全部内容：段落、表格、页眉、页脚。"""
    result: _PageContent = {
        "paragraphs": [],
        "tables": [],
        "header_text": "",
        "footer_text": "",
    }

    # ── 表格 ──────────────────────────────────────────────────
    tables_data, table_bboxes = _extract_page_tables(page)

    # ── 字符 ──────────────────────────────────────────────────
    chars: list[dict] = getattr(page, "chars", []) or []
    filtered_chars = _filter_chars_by_bboxes(chars, table_bboxes)

    if not filtered_chars:
        # 降级：pdf 没有可提取的字符级数据（常见于简单/程序化生成的 PDF）
        return _fallback_process_page(page, tables_data)

    # ── 区域分离 ──────────────────────────────────────────────
    try:
        page_h = float(page.height) if page.height else ref_height
    except Exception:
        page_h = ref_height

    header_top = page_h * HEADER_RATIO
    footer_bottom = page_h * (1.0 - FOOTER_RATIO)

    header_chars = [c for c in filtered_chars if _char_bottom(c) <= header_top]
    footer_chars = [c for c in filtered_chars if _char_top(c) >= footer_bottom]
    body_chars = [
        c
        for c in filtered_chars
        if _char_bottom(c) > header_top and _char_top(c) < footer_bottom
    ]

    result["header_text"] = _chars_to_plain_text(header_chars).strip()
    result["footer_text"] = _chars_to_plain_text(footer_chars).strip()

    # ── 正文段落 ──────────────────────────────────────────────
    result["paragraphs"] = _chars_to_paragraphs(body_chars)
    result["tables"] = tables_data

    # 如果基于 chars 提取的段落全为空，也走降级
    if not result["paragraphs"] or not any(p["text"].strip() for p in result["paragraphs"]):
        return _fallback_process_page(page, tables_data)

    return result


def _fallback_process_page(
    page: pdfplumber.page.Page,
    tables_data: list[dict],
) -> _PageContent:
    """
    当 page.chars 不可用时，降级为 page.extract_text() 纯文本提取。
    """
    result: _PageContent = {
        "paragraphs": [],
        "tables": tables_data,
        "header_text": "",
        "footer_text": "",
    }

    try:
        raw_text = page.extract_text() or ""
    except Exception:
        raw_text = ""

    if raw_text.strip():
        paragraphs = _plain_text_to_paragraphs(raw_text)
        result["paragraphs"] = paragraphs

    return result


def _plain_text_to_paragraphs(raw_text: str) -> list[_StyledParagraph]:
    """
    将 extract_text() 返回的纯文本按空行拆分为段落。
    每个段落只有单一 run（无格式信息）。
    """
    paragraphs: list[_StyledParagraph] = []
    for block in raw_text.split("\n\n"):
        text = block.strip()
        if not text:
            continue
        # 块内可能包含单换行，保留为 <br> 效果（用 \n）
        paragraphs.append({
            "text": text,
            "runs": [{"text": text, "font_name": "Times New Roman", "font_size": 12.0, "bold": False, "italic": False}],
        })
    return paragraphs


# ---------------------------------------------------------------------------
# 表格提取
# ---------------------------------------------------------------------------


def _extract_page_tables(page: pdfplumber.page.Page) -> tuple[list[dict], list[tuple]]:
    """
    提取当前页所有表格。
    返回 (table_data_list, bbox_list)。
    """
    tables: list[dict] = []
    bboxes: list[tuple] = []

    try:
        found = page.find_tables()
    except Exception:
        # 部分 pdfplumber 版本或复杂页面可能无法 find_tables
        return tables, bboxes

    for table_obj in found:
        try:
            cells = table_obj.extract() or []
            if not cells:
                continue
            # 收集非空单元格
            cleaned: list[list[str]] = []
            for row in cells:
                cleaned_row = [
                    (str(c).strip() if c is not None else "")
                    for c in row
                ]
                if any(cleaned_row):
                    cleaned.append(cleaned_row)
            if cleaned:
                tables.append({"cells": cleaned})
            if hasattr(table_obj, "bbox"):
                bboxes.append(tuple(table_obj.bbox))
        except Exception:
            continue

    return tables, bboxes


# ---------------------------------------------------------------------------
# 字符处理
# ---------------------------------------------------------------------------


def _char_top(char: dict) -> float:
    return float(char.get("top", 0))


def _char_bottom(char: dict) -> float:
    return float(char.get("bottom", 0))


def _char_left(char: dict) -> float:
    return float(char.get("x0", 0))


def _filter_chars_by_bboxes(chars: list[dict], bboxes: list[tuple]) -> list[dict]:
    """从字符列表中移除落在表格 bbox 内的字符。"""
    if not bboxes:
        return list(chars)

    result: list[dict] = []
    for ch in chars:
        cx = (ch.get("x0", 0) + ch.get("x1", 0)) / 2
        cy = (ch.get("top", 0) + ch.get("bottom", 0)) / 2
        inside_table = False
        for bbox in bboxes:
            x0, y0, x1, y1 = bbox
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                inside_table = True
                break
        if not inside_table:
            result.append(ch)

    return result


def _chars_to_plain_text(chars: list[dict]) -> str:
    """将字符列表拼接为纯文本（按位置排序）。"""
    if not chars:
        return ""
    sorted_chars = sorted(chars, key=lambda c: (-_char_top(c), _char_left(c)))
    return "".join(c.get("text", "") for c in sorted_chars)


# ---------------------------------------------------------------------------
# 段落构建（核心）
# ---------------------------------------------------------------------------

_LineGroup = list[dict]  # 一行内的字符
_StyledRun = dict[str, Any]  # {text, font_name, font_size, bold, italic}
_StyledParagraph = dict[str, Any]  # {text, runs: [_StyledRun]}


def _chars_to_paragraphs(chars: list[dict]) -> list[_StyledParagraph]:
    """
    将 pdfplumber 字符数组转为结构化段落列表。

    流程：
    1. 按 y 坐标聚行为「行」
    2. 行内按字符属性聚为 styled run
    3. 按句末标点将行合并为段落
    """
    if not chars:
        return []

    lines = _chars_to_lines(chars)
    if not lines:
        return []

    # 每行生成 runs
    line_runs: list[list[_StyledRun]] = []
    for line in lines:
        runs = _line_to_runs(line)
        line_runs.append(runs)

    # 将行合并为段落
    paragraphs = _lines_to_paragraphs(line_runs)
    return paragraphs


def _chars_to_lines(chars: list[dict]) -> list[_LineGroup]:
    """
    按 y 坐标将字符聚为「行」。
    使用 top 坐标聚类，top 差值小于行高 60% 的视为同行。
    """
    if not chars:
        return []

    # 按 y 排序
    sorted_chars = sorted(chars, key=lambda c: (_char_top(c), _char_left(c)))

    # 估算典型行高
    heights = [_char_bottom(c) - _char_top(c) for c in sorted_chars]
    typical_height = mean(heights) if heights else 12.0
    tolerance = max(typical_height * 0.6, 2.0)

    lines: list[_LineGroup] = []
    current_line: _LineGroup = []
    current_top = _char_top(sorted_chars[0])

    for ch in sorted_chars:
        ch_top = _char_top(ch)
        if abs(ch_top - current_top) <= tolerance:
            current_line.append(ch)
        else:
            if current_line:
                # 行内按 x 排序
                current_line.sort(key=lambda c: _char_left(c))
                lines.append(current_line)
            current_line = [ch]
            current_top = ch_top

    if current_line:
        current_line.sort(key=lambda c: _char_left(c))
        lines.append(current_line)

    return lines


def _line_to_runs(line: _LineGroup) -> list[_StyledRun]:
    """
    将一行字符按字体属性聚为 styled runs。
    """
    if not line:
        return []

    runs: list[_StyledRun] = []
    current_text_parts: list[str] = []
    current_font = _char_font_name(line[0])
    current_size = _char_font_size(line[0])
    current_bold = _char_is_bold(line[0])

    for ch in line:
        fn = _char_font_name(ch)
        fs = _char_font_size(ch)
        fb = _char_is_bold(ch)

        # 如果字体属性变化，提交当前 run 并开始新的
        if fn != current_font or abs(fs - current_size) > 0.5 or fb != current_bold:
            if current_text_parts:
                runs.append({
                    "text": "".join(current_text_parts),
                    "font_name": current_font,
                    "font_size": current_size,
                    "bold": current_bold,
                    "italic": False,
                })
            current_text_parts = []
            current_font = fn
            current_size = fs
            current_bold = fb

        current_text_parts.append(ch.get("text", ""))

    if current_text_parts:
        runs.append({
            "text": "".join(current_text_parts),
            "font_name": current_font,
            "font_size": current_size,
            "bold": current_bold,
            "italic": False,
        })

    return runs


def _char_font_name(char: dict) -> str:
    name = str(char.get("fontname", "") or "")
    # pdfplumber 经常在字体名后附加随机字符串（hash），取主要部分
    if "+" in name and len(name) > 10:
        name = name.split("+", 1)[1]
    return name


def _char_font_size(char: dict) -> float:
    size = char.get("size")
    if size is not None:
        s = float(size)
        if MIN_FONT_SIZE <= s <= MAX_FONT_SIZE:
            return s
    return 12.0


def _char_is_bold(char: dict) -> bool:
    fontname = str(char.get("fontname", "") or "").lower()
    return any(kw in fontname for kw in BOLD_KEYWORDS)


def _lines_to_paragraphs(line_runs: list[list[_StyledRun]]) -> list[_StyledParagraph]:
    """
    将行列表合并为段落。
    判断段落边界：如果一行以句末标点结尾，则是段落结束。
    """
    SENTENCE_ENDS = frozenset("。！？.!?）)」』”\"》")

    paragraphs: list[_StyledParagraph] = []
    current_para_runs: list[_StyledRun] = []

    for i, runs in enumerate(line_runs):
        if not runs:
            # 空行 = 段落边界
            if current_para_runs:
                paragraphs.append(_build_paragraph(current_para_runs))
                current_para_runs = []
            continue

        current_para_runs.extend(runs)

        # 在 run 之间可能需要换行符
        if i + 1 < len(line_runs) and line_runs[i + 1]:
            # 加一个换行符分隔
            if current_para_runs:
                current_para_runs.append({
                    "text": "\n",
                    "font_name": current_para_runs[-1]["font_name"] if current_para_runs else "Times New Roman",
                    "font_size": 12.0,
                    "bold": False,
                    "italic": False,
                })

        # 检查是否段落结束
        last_text = runs[-1]["text"].strip() if runs else ""
        if last_text and last_text[-1] in SENTENCE_ENDS:
            paragraphs.append(_build_paragraph(current_para_runs))
            current_para_runs = []

    # 剩余内容
    if current_para_runs:
        paragraphs.append(_build_paragraph(current_para_runs))

    return paragraphs


def _build_paragraph(runs: list[_StyledRun]) -> _StyledParagraph:
    text = "".join(r["text"] for r in runs)
    return {"text": text, "runs": list(runs)}


# ---------------------------------------------------------------------------
# 写入 Word 文档
# ---------------------------------------------------------------------------


def _write_styled_paragraph(doc: Document, para: _StyledParagraph) -> None:
    """将带样式的段落写入 Document。"""
    p = doc.add_paragraph()
    runs = para.get("runs", [])

    if not runs:
        p.add_run(para["text"])
        return

    for run_data in runs:
        text = run_data.get("text", "")
        if not text:
            # 跳过空文本（但保留换行符）
            continue

        run = p.add_run(text)

        font_name = run_data.get("font_name", "Times New Roman")
        font_size = run_data.get("font_size", 12.0)

        run.font.name = font_name
        run.font.size = Pt(font_size) if font_size else DEFAULT_FONT_SIZE
        run.font.bold = run_data.get("bold", False)
        run.font.italic = run_data.get("italic", False)

        # 检测中文并设置东亚字体
        if _contains_cjk(text):
            run.font.name = _pick_cjk_font(font_name)


def _contains_cjk(text: str) -> bool:
    for ch in text:
        cp = ord(ch)
        if (
            (0x4E00 <= cp <= 0x9FFF)
            or (0x3400 <= cp <= 0x4DBF)
            or (0x2E80 <= cp <= 0x2FDF)
            or (0x3000 <= cp <= 0x303F)
            or (0xFF00 <= cp <= 0xFFEF)
            or (0xF900 <= cp <= 0xFAFF)
        ):
            return True
    return False


def _pick_cjk_font(_western_name: str) -> str:
    """选择中文回退字体。"""
    return "宋体"


def _write_table(doc: Document, table_data: dict) -> None:
    """将提取的表格数据写入 Document。"""
    cells = table_data.get("cells", [])
    if not cells:
        return

    max_cols = max((len(row) for row in cells), default=1)
    num_rows = len(cells)

    table: Table = doc.add_table(rows=num_rows, cols=max_cols)
    table.style = "Table Grid"

    for r, row_data in enumerate(cells):
        for c, cell_text in enumerate(row_data):
            if c < max_cols:
                cell = table.cell(r, c)
                cell.text = cell_text
                # 设置单元格内字体
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.font.size = Pt(10)
                        if _contains_cjk(cell_text):
                            run.font.name = "宋体"

    # 表格后加空行
    doc.add_paragraph()


def _write_header_footer(
    doc: Document,
    header_text: str | None,
    footer_text: str | None,
) -> None:
    """将页眉 / 页脚文本写入第一节。"""
    section = doc.sections[0]

    if header_text:
        header = section.header
        if not header.paragraphs:
            header.add_paragraph()
        h_para = header.paragraphs[0]
        h_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = h_para.add_run(header_text)
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(128, 128, 128)

    if footer_text:
        footer = section.footer
        if not footer.paragraphs:
            footer.add_paragraph()
        f_para = footer.paragraphs[0]
        f_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = f_para.add_run(footer_text)
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(128, 128, 128)
