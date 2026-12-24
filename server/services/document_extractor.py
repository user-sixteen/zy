"""文档转 Markdown：把 TXT、Markdown、PDF、DOC、DOCX 统一转换为 Markdown 文本。

DOCX 使用 Python 标准库读取 OOXML；旧版二进制 DOC 调用本机已有的 Microsoft Word
或 LibreOffice 在后台转换为 DOCX，再复用同一条 Markdown 转换流程，无需额外安装 Python 包。
"""

from __future__ import annotations

from io import BytesIO
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree
import zipfile

from pypdf import PdfReader

from utils.errors import ApiError


ALLOWED_EXTENSIONS = {"txt", "md", "markdown", "pdf", "doc", "docx"}
WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{WORD_NAMESPACE}}}"
MAX_OOXML_UNCOMPRESSED_BYTES = 80 * 1024 * 1024
WORD_CONVERSION_TIMEOUT_SECONDS = 60

# 仅操作只读副本、禁用宏和交互提示；finally 中确保文档与 Word 进程被释放。
WORD_TO_DOCX_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$word = $null
$document = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $document = $word.Documents.Open($env:EQA_WORD_INPUT, $false, $true, $false)
    $document.SaveAs2($env:EQA_WORD_OUTPUT, 12)
}
finally {
    if ($null -ne $document) {
        try { $document.Close(0) } catch {}
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($document)
    }
    if ($null -ne $word) {
        try { $word.Quit(0) } catch {}
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
"""


def decode_text_file(data: bytes) -> str:
    """优先按 UTF-8 解码文本，失败时兼容常见的 GB18030 中文编码。"""
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ApiError("文本编码无法识别，请使用 UTF-8 或 GBK 编码保存文件", 400)


def normalize_markdown(text: str) -> str:
    """统一换行和控制字符，去掉多余空行，保留 Markdown 的段落结构。"""
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\v", "\n").replace("\u00a0", " ").replace("\ufeff", "")
    lines = [re.sub(r"[\x01-\x08\x0b\x0e-\x1f\x7f]", "", line).rstrip() for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def markdown_from_plain_text(text: str) -> str:
    """把纯文本安全转成 Markdown，转义可能被误认为格式语法的字符。"""
    text = normalize_markdown(text)
    # 先处理反斜杠，再转义行内语法；尖括号使用实体，避免被当作原始 HTML。
    text = text.replace("\\", "\\\\")
    for character in ("*", "_", "`", "[", "]"):
        text = text.replace(character, f"\\{character}")
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    # 行首的标题、引用、列表和有序列表标记也按普通文字展示。
    text = re.sub(r"(?m)^(\s*)(#{1,6}|[-+]|\d+\.)(?=\s)", r"\1\\\2", text)
    return normalize_markdown(text)


def _read_text_markdown(data: bytes) -> str:
    """Markdown 文件只做编码与换行规范化，保留用户原有排版。"""
    return normalize_markdown(decode_text_file(data))


def _read_pdf_markdown(data: bytes) -> str:
    """提取 PDF 文本层并按页转换为 Markdown；扫描图片型 PDF 会因无文字被拒绝。"""
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise ApiError("暂不支持加密的 PDF，请先解除密码保护", 400)
        pages = [normalize_markdown(page.extract_text() or "") for page in reader.pages]
    except ApiError:
        raise
    except Exception as error:
        raise ApiError("PDF 解析失败，请确认文件完整且未损坏", 400) from error
    return markdown_from_plain_text("\n\n".join(page for page in pages if page))


def _read_ooxml_part(archive: zipfile.ZipFile, name: str, total_size: list[int]) -> bytes:
    """限制 OOXML 解压总量并拒绝带 DTD/实体声明的 XML，防止压缩炸弹与实体注入。"""
    try:
        info = archive.getinfo(name)
    except KeyError as error:
        raise ValueError(f"DOCX 缺少必要部件：{name}") from error
    total_size[0] += info.file_size
    if info.file_size > MAX_OOXML_UNCOMPRESSED_BYTES or total_size[0] > MAX_OOXML_UNCOMPRESSED_BYTES:
        raise ValueError("DOCX 解压后内容过大")
    content = archive.read(info)
    upper = content[:4096].upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise ValueError("DOCX 包含不允许的 XML 声明")
    return content


def _load_paragraph_styles(archive: zipfile.ZipFile, total_size: list[int]) -> dict[str, str]:
    """读取 styles.xml，把本地化样式编号映射为 heading 1~6 或 title。"""
    styles: dict[str, str] = {}
    if "word/styles.xml" not in archive.namelist():
        return styles
    root = ElementTree.fromstring(_read_ooxml_part(archive, "word/styles.xml", total_size))
    for style in root.findall(f"{W}style"):
        style_id = style.get(f"{W}styleId", "")
        name_node = style.find(f"{W}name")
        name = (name_node.get(f"{W}val", "") if name_node is not None else "").strip().lower()
        match = re.fullmatch(r"(?:heading|标题)\s*([1-6])", name)
        if match:
            styles[style_id] = f"heading{match.group(1)}"
        elif name in {"title", "标题"}:
            styles[style_id] = "heading1"
    return styles


def _is_enabled_property(run_properties, tag: str) -> bool:
    """判断 w:b、w:i 等开关属性是否存在且未显式关闭。"""
    if run_properties is None:
        return False
    node = run_properties.find(f"{W}{tag}")
    return node is not None and node.get(f"{W}val", "true").lower() not in {"0", "false", "off"}


def _render_run_markdown(run) -> str:
    """把 Word run 转为行内 Markdown，保留加粗、斜体、删除线、换行和制表符。"""
    chunks: list[str] = []
    for child in run:
        if child.tag == f"{W}t":
            chunks.append(child.text or "")
        elif child.tag == f"{W}tab":
            chunks.append("\t")
        elif child.tag in {f"{W}br", f"{W}cr"}:
            chunks.append("\n")
    raw = "".join(chunks)
    if not raw:
        return ""
    # 行内片段不能用整段纯文本规则做 strip，否则 run 之间原有的空格会丢失。
    escaped = raw.replace("\u00a0", " ").replace("\\", "\\\\")
    for character in ("*", "_", "`", "[", "]"):
        escaped = escaped.replace(character, f"\\{character}")
    escaped = escaped.replace("<", "&lt;").replace(">", "&gt;").replace("\n", "  \n")
    match = re.fullmatch(r"(\s*)(.*?)(\s*)", escaped, flags=re.DOTALL)
    leading, core, trailing = match.groups()
    if not core:
        return leading + trailing
    properties = run.find(f"{W}rPr")
    bold = _is_enabled_property(properties, "b")
    italic = _is_enabled_property(properties, "i")
    strike = _is_enabled_property(properties, "strike") or _is_enabled_property(properties, "dstrike")
    prefix = ("***" if bold and italic else "**" if bold else "*" if italic else "") + ("~~" if strike else "")
    suffix = ("~~" if strike else "") + ("***" if bold and italic else "**" if bold else "*" if italic else "")
    return f"{leading}{prefix}{core}{suffix}{trailing}"


def _heading_level(paragraph, styles: dict[str, str]) -> int:
    """根据段落样式或大纲级别识别 1~6 级标题，识别不到返回 0。"""
    properties = paragraph.find(f"{W}pPr")
    if properties is None:
        return 0
    style_node = properties.find(f"{W}pStyle")
    if style_node is not None:
        style_id = style_node.get(f"{W}val", "")
        normalized = styles.get(style_id, style_id.strip().lower().replace(" ", ""))
        match = re.fullmatch(r"(?:heading|标题)([1-6])", normalized)
        if match:
            return int(match.group(1))
    outline = properties.find(f"{W}outlineLvl")
    if outline is not None:
        try:
            level = int(outline.get(f"{W}val", "9")) + 1
            return level if 1 <= level <= 6 else 0
        except ValueError:
            return 0
    return 0


def _paragraph_markdown(
    paragraph, styles: dict[str, str], inline_only: bool = False, is_first_block: bool = False
) -> str:
    """把一个 Word 段落转换为标题、列表或普通 Markdown 段落。"""
    content = "".join(_render_run_markdown(run) for run in paragraph.iter(f"{W}r")).strip()
    if not content:
        return ""
    if inline_only:
        return content.replace("\n", "<br>")
    level = _heading_level(paragraph, styles)
    if level:
        plain_heading = re.sub(r"(\*{1,3}|~~)", "", content).strip()
        return f"{'#' * level} {plain_heading}"
    properties = paragraph.find(f"{W}pPr")
    numbering = properties.find(f"{W}numPr") if properties is not None else None
    if numbering is not None:
        level_node = numbering.find(f"{W}ilvl")
        try:
            indent = "  " * min(int(level_node.get(f"{W}val", "0")) if level_node is not None else 0, 4)
        except ValueError:
            indent = ""
        return f"{indent}- {content}"
    # 很多公文只有正文样式，没有 Heading 样式；对常见的法律章节与首行标题做保守识别。
    plain = re.sub(r"(\*{1,3}|~~)", "", content).strip()
    chapter = re.match(r"^第[一二三四五六七八九十百千零〇]+([编章节])", plain)
    if chapter:
        level = {"编": 1, "章": 2, "节": 3}[chapter.group(1)]
        return f"{'#' * level} {plain}"
    if re.fullmatch(r"目\s*录", plain):
        return "## 目录"
    if is_first_block and len(plain) <= 60 and "\n" not in plain and not re.search(r"[。；，,！？.!?]$", plain):
        return f"# {plain}"
    return content


def _table_markdown(table, styles: dict[str, str]) -> str:
    """把 Word 表格转换为 GFM 表格，首行作为表头，单元格内换行用 <br> 保留。"""
    rows: list[list[str]] = []
    for row in table.findall(f"{W}tr"):
        cells: list[str] = []
        for cell in row.findall(f"{W}tc"):
            parts = [_paragraph_markdown(p, styles, inline_only=True) for p in cell.findall(f"{W}p")]
            value = " ".join(part for part in parts if part).replace("|", "\\|").strip()
            cells.append(value or " ")
        if cells:
            rows.append(cells)
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    rows = [row + [" "] * (width - len(row)) for row in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows[1:])
    return "\n".join(lines)


def _collect_markdown_blocks(container, styles: dict[str, str], blocks: list[str]) -> None:
    """按文档顺序遍历正文，转换段落、表格及内容控件中的嵌套结构。"""
    for child in container:
        if child.tag == f"{W}p":
            block = _paragraph_markdown(child, styles, is_first_block=not blocks)
            if block:
                blocks.append(block)
        elif child.tag == f"{W}tbl":
            block = _table_markdown(child, styles)
            if block:
                blocks.append(block)
        elif child.tag in {f"{W}sdt", f"{W}sdtContent", f"{W}customXml"}:
            _collect_markdown_blocks(child, styles, blocks)


def markdown_from_docx_bytes(data: bytes) -> str:
    """用 zipfile 与 ElementTree 把 DOCX 的标题、正文、强调和表格转换为 Markdown。"""
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            names = archive.namelist()
            if len(names) > 5000:
                raise ValueError("DOCX 内部文件数量异常")
            total_size = [0]
            styles = _load_paragraph_styles(archive, total_size)
            document_xml = _read_ooxml_part(archive, "word/document.xml", total_size)
            root = ElementTree.fromstring(document_xml)
    except Exception as error:
        raise ValueError(f"DOCX 结构无效：{error}") from error

    body = root.find(f"{W}body")
    if body is None:
        raise ValueError("DOCX 缺少正文")
    blocks: list[str] = []
    _collect_markdown_blocks(body, styles, blocks)
    return normalize_markdown("\n\n".join(blocks))


def _convert_doc_with_word(data: bytes) -> bytes:
    """调用本机已安装的 Microsoft Word，把旧版 .doc 只读转换为临时 DOCX 字节。"""
    with tempfile.TemporaryDirectory(prefix="eqa-word-") as directory:
        input_path = Path(directory) / "source.doc"
        output_path = Path(directory) / "converted.docx"
        input_path.write_bytes(data)
        environment = os.environ.copy()
        environment["EQA_WORD_INPUT"] = str(input_path)
        environment["EQA_WORD_OUTPUT"] = str(output_path)
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WORD_TO_DOCX_SCRIPT],
            capture_output=True,
            timeout=WORD_CONVERSION_TIMEOUT_SECONDS,
            env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
        if completed.returncode != 0 or not output_path.is_file():
            detail = completed.stderr.decode("utf-8", errors="replace")[-300:]
            raise RuntimeError(f"Microsoft Word 转换失败：{detail.strip()}")
        return output_path.read_bytes()


def _convert_doc_with_libreoffice(data: bytes) -> bytes:
    """在没有 Microsoft Word 的系统中，尝试用已安装的 LibreOffice 无界面转换 DOC。"""
    executable = shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        raise RuntimeError("未找到 LibreOffice")
    with tempfile.TemporaryDirectory(prefix="eqa-lo-") as directory:
        input_path = Path(directory) / "source.doc"
        input_path.write_bytes(data)
        completed = subprocess.run(
            [executable, "--headless", "--convert-to", "docx", "--outdir", directory, str(input_path)],
            capture_output=True,
            timeout=WORD_CONVERSION_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
        output_path = Path(directory) / "source.docx"
        if completed.returncode != 0 or not output_path.is_file():
            raise RuntimeError("LibreOffice 转换失败")
        return output_path.read_bytes()


def _read_legacy_doc_markdown(data: bytes) -> str:
    """转换旧版二进制 DOC；若文件实际是 DOCX/ZIP，则直接走无依赖的 OOXML 解析。"""
    if data.startswith(b"PK"):
        try:
            return markdown_from_docx_bytes(data)
        except ValueError:
            pass
    if os.name == "nt":
        try:
            return markdown_from_docx_bytes(_convert_doc_with_word(data))
        except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
            pass
    try:
        return markdown_from_docx_bytes(_convert_doc_with_libreoffice(data))
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        pass
    raise ApiError(
        "旧版 .doc 解析失败。请确认文件未加密、未损坏，且服务器上的 Microsoft Word 可正常使用；也可以将文件另存为 .docx 后重新上传。",
        400,
    )


def extract_document_markdown(data: bytes, extension: str) -> str:
    """把任意受支持的办公文档统一转换为 Markdown 字符串，供向量切分与页面预览。"""
    ext = extension.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise ApiError("仅支持 TXT、Markdown、PDF、Word（.doc/.docx）文件", 400)
    try:
        if ext in {"md", "markdown"}:
            markdown = _read_text_markdown(data)
        elif ext == "txt":
            markdown = markdown_from_plain_text(decode_text_file(data))
        elif ext == "pdf":
            markdown = _read_pdf_markdown(data)
        elif ext == "docx":
            try:
                markdown = markdown_from_docx_bytes(data)
            except ValueError as error:
                if os.name == "nt":
                    # 兼容扩展名误写为 .docx 的旧版二进制 Word 文档。
                    markdown = markdown_from_docx_bytes(_convert_doc_with_word(data))
                else:
                    raise ApiError("DOCX 解析失败，请确认文件未加密且未损坏", 400) from error
        else:
            markdown = _read_legacy_doc_markdown(data)
    except ApiError:
        raise
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as error:
        raise ApiError("Word 文档解析失败，请确认文件未加密、未损坏且格式正确", 400) from error
    if not markdown.strip():
        raise ApiError("没有从文件中提取到文字，请检查文档是否为空白、纯图片或扫描件", 400)
    return normalize_markdown(markdown)

