"""演示知识入库脚本：把 server/demo_documents 下的四份制度文档写入 MySQL 与 Chroma。"""

from __future__ import annotations

from pathlib import Path
import shutil
import uuid

from app import create_app
from extensions import db
from models import Document, KnowledgeBase, User
from services.document_extractor import extract_document_markdown
from services.rag_service import get_rag_service


DEMO_DIR = Path(__file__).resolve().parent / "demo_documents"
DEMO_DOCUMENTS = [
    ("新员工入职指引.md", "新员工入职指引", "入职培训"),
    ("考勤与休假制度.md", "考勤与休假制度", "规章制度"),
    ("费用报销规范.md", "费用报销规范", "财务制度"),
    ("信息安全与数据保密规范.md", "信息安全与数据保密规范", "信息安全"),
]


def seed_demo_documents() -> None:
    """逐份提取、切分并向量化演示文档；重复执行时跳过已经入库的同名文档。"""
    app = create_app()
    with app.app_context():
        admin = User.query.filter_by(username="admin").first()
        if admin is None:
            raise RuntimeError("未找到 admin 账号，请先执行 database/init.sql 初始化数据库")

        rag = get_rag_service()
        default_base = KnowledgeBase.query.order_by(KnowledgeBase.id.asc()).first()
        if default_base is None:
            default_base = KnowledgeBase(
                name="企业制度知识库",
                description="公司制度、入职、财务与信息安全演示文档",
                collection_name="pending-default",
                created_by=admin.id,
            )
            db.session.add(default_base)
            db.session.flush()
            default_base.collection_name = rag.ensure_collection(default_base.id)
            db.session.commit()
        upload_dir = Path(app.config["UPLOAD_FOLDER"])
        upload_dir.mkdir(parents=True, exist_ok=True)
        markdown_dir = Path(app.config["MARKDOWN_FOLDER"])
        markdown_dir.mkdir(parents=True, exist_ok=True)

        for filename, title, category in DEMO_DOCUMENTS:
            existing = Document.query.filter_by(title=title).first()
            if existing is not None:
                print(f"[跳过] {title} 已存在（状态：{existing.status}）")
                if existing.status == "failed":
                    print("       如需重试，请先在知识库管理页面删除该失败记录后重新运行本脚本。")
                continue

            source_path = DEMO_DIR / filename
            data = source_path.read_bytes()
            markdown = extract_document_markdown(data, "md")
            stored_name = f"{uuid.uuid4().hex}.md"
            shutil.copyfile(source_path, upload_dir / stored_name)
            (markdown_dir / f"{Path(stored_name).stem}.md").write_text(markdown, encoding="utf-8")

            document = Document(
                knowledge_base_id=default_base.id,
                title=title,
                original_name=filename,
                stored_name=stored_name,
                file_ext="md",
                file_size=len(data),
                category=category,
                status="processing",
                uploaded_by=admin.id,
            )
            db.session.add(document)
            db.session.commit()
            try:
                chunk_count = rag.ingest_document(
                    document.id,
                    default_base.id,
                    markdown,
                    {"title": title, "category": category, "source": filename},
                )
                document.status = "ready"
                document.chunk_count = chunk_count
                db.session.commit()
                print(f"[完成] {title} → {chunk_count} 个知识片段")
            except Exception as error:
                db.session.rollback()
                document = db.session.get(Document, document.id)
                document.status = "failed"
                document.error_message = f"{type(error).__name__}: {error}"[:500]
                db.session.commit()
                raise RuntimeError(
                    f"《{title}》向量化失败：请确认 Ollama 已启动并已拉取嵌入模型 qwen3-embedding:4b。原始错误：{error}"
                ) from error


if __name__ == "__main__":
    seed_demo_documents()

