"""文件正文提取服务：PDF / Word / PPT / Excel / 纯文本。"""
from __future__ import annotations

from pathlib import Path


def extract_text(path: Path, file_type: str = "") -> tuple[str, int, str]:
    """返回 (正文文本, 页数/工作表数, 提取器名称)。失败不抛异常，返回空正文。"""
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            parts = []
            for page in reader.pages:
                try:
                    parts.append(page.extract_text() or "")
                except Exception:
                    parts.append("")
            return "\n".join(parts), len(reader.pages), "pypdf"

        if suffix in (".docx", ".doc"):
            if suffix == ".docx":
                from docx import Document
                doc = Document(str(path))
                parts = [p.text for p in doc.paragraphs if p.text.strip()]
                for table in doc.tables:
                    for row in table.rows:
                        parts.append(" | ".join(cell.text for cell in row.cells))
                return "\n".join(parts), len(doc.paragraphs), "python-docx"
            return "", 0, "unsupported(.doc)"

        if suffix == ".pptx":
            from pptx import Presentation
            prs = Presentation(str(path))
            parts = []
            for slide in prs.slides:
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        for para in shape.text_frame.paragraphs:
                            text = "".join(run.text for run in para.runs)
                            if text.strip():
                                parts.append(text)
            return "\n".join(parts), len(prs.slides), "python-pptx"

        if suffix in (".xlsx", ".xlsm"):
            from openpyxl import load_workbook
            wb = load_workbook(str(path), data_only=True, read_only=True)
            sheet_count = len(wb.worksheets)
            parts = []
            for ws in wb.worksheets:
                parts.append(f"[工作表: {ws.title}]")
                for row in ws.iter_rows(values_only=True):
                    vals = [str(v) for v in row if v is not None]
                    if vals:
                        parts.append(" | ".join(vals))
            wb.close()
            return "\n".join(parts), sheet_count, "openpyxl"

        if suffix in (".txt", ".md", ".csv", ".json"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            return text, 1, "plain-text"
    except Exception as exc:
        return f"[提取失败: {type(exc).__name__}: {exc}]", 0, "error"
    return "", 0, "no-extractor"
