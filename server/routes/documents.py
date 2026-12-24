"""知识文档接口：管理员上传/删除，登录用户可浏览并只读预览知识内容。"""

from __future__ import annotations

from pathlib import Path
import logging
import uuid

from flask import Blueprint, current_app, g, request

from extensions import db
from models import Document, KnowledgeBase
from services.document_extractor import ALLOWED_EXTENSIONS, extract_document_markdown
from services.rag_service import get_rag_service
from utils.errors import ApiError
from utils.responses import failure, success
from utils.security import admin_required, login_required


logger = logging.getLogger(__name__)
documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")


def _safe_int(value, default: int, minimum: int = 1, maximum: int = 100) -> int:
    """把查询参数安全转换为限定范围内的整数。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(number, maximum))


def _mark_failed(document: Document, error: Exception) -> Document:
    """在向量化失败后回滚事务，并持久化失败状态供管理员查看。"""
    db.session.rollback()
    document = db.session.get(Document, document.id)
    document.status = "failed"
    document.chunk_count = 0
    document.error_message = f"{type(error).__name__}: {error}"[:500]
    db.session.commit()
    return document


def _markdown_cache_path(stored_name: str) -> Path:
    """根据原始文件随机存储名返回对应 Markdown 缓存路径，避免暴露用户文件名。"""
    return Path(current_app.config["MARKDOWN_FOLDER"]) / f"{Path(stored_name).stem}.md"


def _resolve_knowledge_base(raw_value) -> KnowledgeBase | None:
    """解析请求中的知识库编号；未传时使用默认的首个知识库，编号无效时返回 404。"""
    if raw_value in (None, ""):
        return KnowledgeBase.query.order_by(KnowledgeBase.id.asc()).first()
    try:
        knowledge_base_id = int(raw_value)
    except (TypeError, ValueError):
        raise ApiError("知识库编号格式不正确", 400) from None
    base = db.session.get(KnowledgeBase, knowledge_base_id)
    if base is None:
        raise ApiError("知识库不存在或已被删除", 404)
    return base


@documents_bp.get("")
@login_required
def list_documents():
    """分页查询文档；普通用户只能看到已就绪文档，管理员可按条件筛选全部。"""
    page = _safe_int(request.args.get("page"), 1, 1, 100000)
    page_size = _safe_int(request.args.get("page_size"), 8, 1, 50)
    keyword = str(request.args.get("keyword", "")).strip()[:80]
    category = str(request.args.get("category", "")).strip()[:50]
    status = str(request.args.get("status", "")).strip()
    is_admin = g.current_user.role == "admin"

    base = _resolve_knowledge_base(request.args.get("knowledge_base_id"))
    if base is None:
        return success({"items": [], "total": 0, "page": page, "page_size": page_size, "pages": 0, "categories": [], "knowledge_base_id": None})

    query = Document.query.filter(Document.knowledge_base_id == base.id)
    if not is_admin:
        query = query.filter(Document.status == "ready")
    elif status in {"ready", "processing", "failed"}:
        query = query.filter(Document.status == status)
    if keyword:
        query = query.filter(Document.title.ilike(f"%{keyword}%"))
    if category:
        query = query.filter(Document.category == category)

    pagination = query.order_by(Document.created_at.desc(), Document.id.desc()).paginate(
        page=page, per_page=page_size, error_out=False
    )
    category_query = db.session.query(Document.category).filter(Document.knowledge_base_id == base.id)
    if not is_admin:
        category_query = category_query.filter(Document.status == "ready")
    categories = [row[0] for row in category_query.distinct().order_by(Document.category).all() if row[0]]

    return success(
        {
            "items": [document.to_dict() for document in pagination.items],
            "total": pagination.total,
            "page": page,
            "page_size": page_size,
            "pages": pagination.pages,
            "categories": sorted(categories),
            "knowledge_base_id": base.id,
        }
    )


@documents_bp.post("")
@admin_required
def upload_document():
    """接收管理员上传的文件，统一转换为 Markdown 后切分并写入 Chroma。"""
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        raise ApiError("请选择要上传的知识文档", 400)

    raw_name = upload.filename.replace("\\", "/").split("/")[-1].strip()
    extension = Path(raw_name).suffix.lower().lstrip(".")
    if extension not in ALLOWED_EXTENSIONS:
        raise ApiError("仅支持 TXT、Markdown、PDF、Word（.doc/.docx）文件", 400)

    data = upload.read()
    max_bytes = current_app.config["MAX_UPLOAD_MB"] * 1024 * 1024
    if len(data) == 0:
        raise ApiError("不能上传空文件", 400)
    if len(data) > max_bytes:
        raise ApiError(f"文件不能超过 {current_app.config['MAX_UPLOAD_MB']} MB", 413)

    title = str(request.form.get("title", "")).strip() or Path(raw_name).stem
    category = str(request.form.get("category", "")).strip() or "未分类"
    if len(title) > 100:
        raise ApiError("文档标题不能超过 100 个字符", 400)
    if len(category) > 50:
        raise ApiError("文档分类不能超过 50 个字符", 400)

    knowledge_base = _resolve_knowledge_base(request.form.get("knowledge_base_id"))
    if knowledge_base is None:
        raise ApiError("请先创建知识库，再上传文档", 400)

    # 所有上传格式先统一转换成 Markdown，后续预览、切分和向量化共用这一份内容。
    markdown = extract_document_markdown(data, extension)
    stored_name = f"{uuid.uuid4().hex}.{extension}"
    upload_dir = Path(current_app.config["UPLOAD_FOLDER"])
    upload_dir.mkdir(parents=True, exist_ok=True)
    file_path = upload_dir / stored_name
    file_path.write_bytes(data)
    markdown_path = _markdown_cache_path(stored_name)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(markdown, encoding="utf-8")

    document = Document(
        knowledge_base_id=knowledge_base.id,
        title=title,
        original_name=raw_name[:255],
        stored_name=stored_name,
        file_ext=extension,
        file_size=len(data),
        category=category,
        status="processing",
        uploaded_by=g.current_user.id,
    )
    db.session.add(document)
    db.session.commit()

    try:
        rag = get_rag_service()
        chunk_count = rag.ingest_document(
            document_id=document.id,
            knowledge_base_id=document.knowledge_base_id,
            text=markdown,
            metadata={"title": title, "category": category, "source": raw_name},
        )
        document.status = "ready"
        document.chunk_count = chunk_count
        document.error_message = None
        db.session.commit()
    except Exception as error:
        logger.exception("文档 %s 向量化失败", document.id)
        # 批量写入若发生部分失败，尽最大努力清理可能残留的片段，避免孤立向量被检索。
        try:
            get_rag_service().delete_document(document.id, document.knowledge_base_id)
        except Exception:
            logger.warning("清理文档 %s 的残留向量失败，将在删除失败记录时再次处理", document.id)
        document = _mark_failed(document, error)
        return failure(
            "文件已保存，但向量化失败。请确认 Ollama 已启动且嵌入模型可用，随后可删除并重新上传。",
            503,
            data=document.to_dict(),
        )

    return success(document.to_dict(), "文档已转换为 Markdown 并完成入库，可以开始提问", 201)


@documents_bp.get("/<int:document_id>/content")
@login_required
def preview_document(document_id: int):
    """以 Markdown 只读预览正文；旧文档首次预览时自动转换并缓存为 .md。"""
    document = db.session.get(Document, document_id)
    if document is None or (g.current_user.role != "admin" and document.status != "ready"):
        raise ApiError("文档不存在或尚不可阅读", 404)

    upload_dir = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    file_path = (upload_dir / document.stored_name).resolve()
    if upload_dir not in file_path.parents or not file_path.is_file():
        raise ApiError("原始文件不存在，可能已被移动或清理", 404)

    markdown_path = _markdown_cache_path(document.stored_name)
    if markdown_path.is_file():
        markdown = markdown_path.read_text(encoding="utf-8")
    else:
        markdown = extract_document_markdown(file_path.read_bytes(), document.file_ext)
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(markdown, encoding="utf-8")
    return success(
        {
            "document": document.to_dict(),
            "content": markdown,
            "char_count": len(markdown),
            "format": "markdown",
        }
    )


@documents_bp.delete("/<int:document_id>")
@admin_required
def delete_document(document_id: int):
    """管理员删除文档：同步移除 Chroma 向量、MySQL 记录与服务器上的原始文件。"""
    document = db.session.get(Document, document_id)
    if document is None:
        raise ApiError("文档不存在或已被删除", 404)

    if document.status == "ready":
        try:
            get_rag_service().delete_document(document.id, document.knowledge_base_id)
        except Exception as error:
            logger.exception("删除文档 %s 的向量失败", document.id)
            raise ApiError("向量库暂时不可用，文档尚未删除，请稍后重试", 503) from error

    stored_name = document.stored_name
    db.session.delete(document)
    db.session.commit()

    # 数据记录已删除；原始文件与转换后的 Markdown 缓存分别清理，失败只记录日志。
    for file_path in (
        Path(current_app.config["UPLOAD_FOLDER"]) / stored_name,
        _markdown_cache_path(stored_name),
    ):
        try:
            if file_path.exists():
                file_path.unlink()
        except OSError:
            logger.warning("文件清理失败：%s", file_path.name)
    return success({"id": document_id}, "文档及其知识片段已删除")

