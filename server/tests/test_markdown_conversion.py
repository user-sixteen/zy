"""Word 转 Markdown 测试：覆盖 DOCX 结构解析、落库缓存与旧版 DOC 转换入口。"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
import zipfile

from extensions import db
from models import Document
import services.document_extractor as extractor
from services.document_extractor import extract_document_markdown


WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def build_sample_docx() -> bytes:
    """用标准库生成含标题、加粗、列表、表格的最小 DOCX，避免依赖 Office 或第三方库。"""
    styles = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{WORD_NS}"><w:style w:type="paragraph" w:styleId="1"><w:name w:val="heading 1"/></w:style></w:styles>'''
    document = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="{WORD_NS}"><w:body>
  <w:p><w:pPr><w:pStyle w:val="1"/></w:pPr><w:r><w:t>员工差旅制度</w:t></w:r></w:p>
  <w:p><w:r><w:t xml:space="preserve">欢迎加入 </w:t></w:r><w:r><w:rPr><w:b/></w:rPr><w:t>研发部</w:t></w:r><w:r><w:t>。</w:t></w:r></w:p>
  <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>上海住宿上限为 600 元。</w:t></w:r></w:p>
  <w:tbl>
    <w:tr><w:tc><w:p><w:r><w:t>项目</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>标准</w:t></w:r></w:p></w:tc></w:tr>
    <w:tr><w:tc><w:p><w:r><w:t>住宿</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>600 元</w:t></w:r></w:p></w:tc></w:tr>
  </w:tbl>
</w:body></w:document>'''
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/styles.xml", styles)
        archive.writestr("word/document.xml", document)
    return buffer.getvalue()


def test_docx_is_converted_to_markdown_with_formatting():
    """DOCX 的标题、加粗、列表和表格应转换为对应 Markdown 语法。"""
    expected = """# 员工差旅制度

欢迎加入 **研发部**。

- 上海住宿上限为 600 元。

| 项目 | 标准 |
| --- | --- |
| 住宿 | 600 元 |"""
    assert extract_document_markdown(build_sample_docx(), "docx") == expected


def test_plain_text_is_escaped_as_markdown():
    """TXT 中像 Markdown 的符号按普通文字转义，避免意外变成标题或强调。"""
    result = extract_document_markdown("# 不是标题 *不是斜体*".encode("utf-8"), "txt")
    assert result == "\\# 不是标题 \\*不是斜体\\*"


def test_docx_upload_caches_markdown_for_rag_and_preview(client, admin_headers, app):
    """DOCX 上传后应将同一份 Markdown 交给 RAG、保存为 .md 缓存并用于预览。"""
    response = client.post(
        "/api/documents",
        data={"file": (BytesIO(build_sample_docx()), "员工差旅制度.docx"), "title": "员工差旅制度", "category": "财务制度"},
        headers=admin_headers,
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    created = response.get_json()["data"]
    assert created["file_ext"] == "docx"
    assert created["status"] == "ready"

    ingested = app.fake_rag.ingested[0]
    assert ingested["text"].startswith("# 员工差旅制度")
    assert "**研发部**" in ingested["text"]
    with app.app_context():
        stored_name = db.session.get(Document, created["id"]).stored_name
    cache_path = Path(app.config["MARKDOWN_FOLDER"]) / f"{Path(stored_name).stem}.md"
    assert cache_path.is_file()
    assert cache_path.read_text(encoding="utf-8") == ingested["text"]

    preview = client.get(f"/api/documents/{created['id']}/content", headers=admin_headers)
    assert preview.status_code == 200
    data = preview.get_json()["data"]
    assert data["format"] == "markdown"
    assert data["content"] == ingested["text"]


def test_legacy_doc_uses_word_conversion_and_reuses_docx_parser(monkeypatch):
    """旧版二进制 DOC 应交给本机 Word 转换，再复用同一套 Markdown 解析器。"""
    converted = build_sample_docx()
    monkeypatch.setattr(extractor.os, "name", "nt")
    monkeypatch.setattr(extractor, "_convert_doc_with_word", lambda data: converted)
    result = extract_document_markdown(b"\xd0\xcf\x11\xe0legacy-binary-doc", "doc")
    assert result.startswith("# 员工差旅制度")
    assert "| 住宿 | 600 元 |" in result

