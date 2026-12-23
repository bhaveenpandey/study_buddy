import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

TEXT = "txt md markdown csv tsv yaml yml py log tex xml".split()
FORMATS = TEXT + "pdf docx pptx xlsx json rtf html htm odt".split()


def extract(name, raw):
    ext = Path(name).suffix.lower()[1:]
    stream = BytesIO(raw)
    if ext not in FORMATS:
        raise ValueError("Unsupported format. Export as PDF or paste the text.")
    if ext in {"docx", "pptx", "xlsx", "odt"}:
        with ZipFile(stream) as archive:
            if sum(i.file_size for i in archive.infolist()) > 80_000_000:
                raise ValueError("Expanded document exceeds 80 MB.")
        stream.seek(0)
    if ext == "pdf":
        from pypdf import PdfReader
        return "\n\n".join(p.extract_text() or "" for p in PdfReader(stream).pages)
    if ext == "docx":
        from docx import Document
        from docx.text.paragraph import Paragraph
        return "\n".join(
            block.text if isinstance(block, Paragraph) else
            "\n".join("\t".join(c.text for c in row.cells) for row in block.rows)
            for block in Document(stream).iter_inner_content()
        )
    if ext == "pptx":
        from pptx import Presentation
        lines = []
        for slide in Presentation(stream).slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    lines.append(shape.text)
                if shape.has_table:
                    lines.extend("\t".join(c.text for c in r.cells) for r in shape.table.rows)
        return "\n".join(lines)
    if ext == "xlsx":
        from openpyxl import load_workbook
        book = load_workbook(stream, read_only=True, data_only=True)
        try:
            lines = []
            for sheet in book:
                for row in sheet.iter_rows(values_only=True):
                    if any(v is not None for v in row):
                        lines.append("\t".join("" if v is None else str(v) for v in row))
            return "\n".join(lines)
        finally:
            book.close()
    if ext == "odt":
        from defusedxml.ElementTree import fromstring
        with ZipFile(stream) as archive:
            root = fromstring(archive.read("content.xml"))
        return "\n".join("".join(e.itertext()) for e in root.iter()
                         if e.tag.endswith(("}p", "}h")))
    if ext == "rtf":
        from striprtf.striprtf import rtf_to_text
        return rtf_to_text(raw.decode("latin1"))
    if ext == "json":
        return json.dumps(json.loads(raw), ensure_ascii=False, indent=2, allow_nan=False)
    text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    if "\x00" in text:
        raise ValueError("Expected a text file.")
    if ext in {"html", "htm"}:
        from bs4 import BeautifulSoup
        return BeautifulSoup(text, "html.parser").get_text("\n", strip=True)
    return text
