"""Bounded uploads, immutable revisions and Unicode PDF / OOXML exports."""
import base64
import io
import re
import zipfile
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

import pymupdf
from fastapi import HTTPException
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from ..models import Document, DocumentRevision

MAX_FILE = 5 * 1024 * 1024
MAX_TEXT = 50000


@event.listens_for(Session, "before_flush")
def capture_document_versions(db, _context, _instances):
    for doc in list(db.new) + list(db.dirty):
        if not isinstance(doc, Document):
            continue
        state = inspect(doc)
        if doc in db.new or any(state.attrs[k].history.has_changes() for k in ("content", "status")):
            db.add(DocumentRevision(document=doc, content=doc.content, status=doc.status,
                                    actor=db.info.get("actor_name", "Relevo")))


def decode_file(filename: str, encoded: str) -> tuple[str, bytes, str, str]:
    name = re.sub(r"[^\w .()-]", "_", Path(filename.replace("\\", "/")).name)[:160]
    try:
        data = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise HTTPException(422, "file.invalid")
    if not data or len(data) > MAX_FILE:
        raise HTTPException(413, "file.size")
    ext = Path(name).suffix.lower()
    try:
        if ext == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise ValueError()
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if pdf.needs_pass or len(pdf) > 30:
                    raise ValueError()
                pages = []
                total = 0
                for i, page in enumerate(pdf):
                    text = page.get_text()
                    total += len(text)
                    if total > MAX_TEXT:
                        raise ValueError()
                    pages.append(f"[Page {i + 1}]\n{text}")
                text = "\n".join(pages)
            media = "application/pdf"
        elif ext == ".docx":
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if len(archive.infolist()) > 1000 or sum(x.file_size for x in archive.infolist()) > 10 * 1024 * 1024:
                    raise ValueError()
                xml = archive.read("word/document.xml")
                if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
                    raise ValueError()
                tree = ET.fromstring(xml)
                ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
                text = "\n".join("".join(p.itertext()) for p in tree.findall(".//w:p", ns))
            media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        elif ext in (".txt", ".md"):
            text = data.decode("utf-8-sig")
            media = "text/plain"
        else:
            raise ValueError()
        if len(text) > MAX_TEXT or "\x00" in text:
            raise ValueError()
    except Exception:
        raise HTTPException(422, "file.invalid")
    return name, data, text.strip(), media


def pdf_bytes(title: str, content: str) -> bytes:
    # MuPDF's built-in Noto fonts cover Romanian and Cyrillic without system fonts.
    content = re.sub(r"\n{4,}", "\n\n\n", content)
    html = f'<h1>{escape(title)}</h1><div>{escape(content).replace(chr(10), "<br>")}</div>'
    stream = io.BytesIO()
    writer = pymupdf.DocumentWriter(stream)
    story = pymupdf.Story(html=html, user_css="body {font-family: sans-serif; font-size: 11pt; line-height: 1.5} h1 {font-size: 18pt; color: black; margin-bottom: 20pt} div {overflow-wrap: anywhere}")
    more = True
    pages = 0
    while more:
        pages += 1
        if pages > 100:
            writer.close()
            raise HTTPException(422, "file.size")
        device = writer.begin_page(pymupdf.Rect(0, 0, 595, 842))
        more, _ = story.place(pymupdf.Rect(50, 50, 545, 792))
        story.draw(device)
        writer.end_page()
    writer.close()
    return stream.getvalue()


def docx_bytes(title: str, content: str) -> bytes:
    # Minimal editable Office Open XML, using only escaped text and explicit styles.
    def paragraph(text, style="Normal"):
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
    body = paragraph(title, "Title") + "".join(paragraph(line) for line in content.splitlines())
    xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>',
        "_rels/.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "word/document.xml": f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr></w:body></w:document>',
        "word/styles.xml": '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial"/><w:color w:val="000000"/><w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style><w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="360"/><w:keepNext/></w:pPr><w:rPr><w:b/><w:color w:val="000000"/><w:sz w:val="36"/></w:rPr></w:style></w:styles>',
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, value in files.items():
            z.writestr(name, xml + value)
    return out.getvalue()
