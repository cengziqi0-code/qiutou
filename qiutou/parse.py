from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._chunks: list[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs) -> None:  # type: ignore[override]
        if tag in {"script", "style", "noscript"}:
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip = False
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "tr"}:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self._chunks.append(data)

    def text(self) -> str:
        raw = " ".join(self._chunks)
        return re.sub(r"[ \t]+", " ", raw)


def _read_bytes(path: Path) -> bytes:
    return path.read_bytes()


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    return "\n".join(pages)


def parse_docx(path: Path) -> str:
    from docx import Document

    doc = Document(str(path))
    return "\n".join(p.text for p in doc.paragraphs)


def parse_html(text: str) -> str:
    parser = _HTMLText()
    parser.feed(text)
    return parser.text()


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = parse_pdf(path)
    elif suffix in {".docx"}:
        text = parse_docx(path)
    elif suffix in {".html", ".htm"}:
        text = parse_html(_decode_text(_read_bytes(path)))
    elif suffix in {".md", ".txt", ".csv"}:
        text = _decode_text(_read_bytes(path))
    else:
        text = _decode_text(_read_bytes(path))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 20:
        raise ValueError("未能从文件中抽出足够文本，请改用 PDF / Word / HTML / Markdown")
    return text
