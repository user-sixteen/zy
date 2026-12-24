"""后端测试夹具：使用内存 SQLite、临时上传目录与可控的假 RAG 服务。"""

from __future__ import annotations

from pathlib import Path
import sys

import pytest


SERVER_DIR = Path(__file__).resolve().parents[1]
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from app import create_app  # noqa: E402
from extensions import db  # noqa: E402
from models import KnowledgeBase, User  # noqa: E402
from services.rag_service import RAGError  # noqa: E402
from utils.security import md5_password  # noqa: E402


class FakeRAGService:
    """记录调用参数的 RAG 替身，用于隔离测试路由、数据库和权限逻辑。"""

    def __init__(self):
        """初始化调用记录与可切换的错误注入开关。"""
        self.ingested = []
        self.deleted = []
        self.asked = []
        self.stream_asked = []
        self.ensured = []
        self.ingest_error = None
        self.answer_error = None
        self.stream_error = None
        self.stream_error_after_tokens = None

    def ensure_collection(self, knowledge_base_id: int) -> str:
        """记录新知识库 collection 创建并返回与真实服务一致的名称。"""
        self.ensured.append(knowledge_base_id)
        return f"kb_{knowledge_base_id}"

    def ingest_document(self, document_id: int, knowledge_base_id: int, text: str, metadata: dict) -> int:
        """返回确定的片段数并记录所属知识库；若设置了错误则模拟 Ollama 不可用。"""
        if self.ingest_error:
            raise self.ingest_error
        self.ingested.append({"document_id": document_id, "knowledge_base_id": knowledge_base_id, "text": text, "metadata": metadata})
        return 3

    def delete_document(self, document_id: int, knowledge_base_id: int) -> int:
        """记录被删除的文档编号及所属知识库并返回清理数量。"""
        self.deleted.append((document_id, knowledge_base_id))
        return 3

    def ask(self, question: str, knowledge_base_id: int = 1, history: list[dict] | None = None, top_k: int | None = None) -> dict:
        """记录问题和历史，返回带引用来源的可预测回答。"""
        if self.answer_error:
            raise self.answer_error
        self.asked.append({"question": question, "knowledge_base_id": knowledge_base_id, "history": history or [], "top_k": top_k})
        return {
            "answer": f"根据制度，{question} 的答案是按流程办理。[资料1]",
            "sources": [
                {
                    "index": 1,
                    "knowledge_base_id": knowledge_base_id,
                    "document_id": 1,
                    "title": "费用报销规范",
                    "category": "财务制度",
                    "chunk_index": 0,
                    "source": "费用报销规范.md",
                    "relevance": 0.93,
                    "excerpt": "费用应在发生后 30 天内提交报销。",
                }
            ],
            "answered_by": "qwen3:8b",
        }

    def stream_ask(self, question: str, knowledge_base_id: int = 1, history: list[dict] | None = None, top_k: int | None = None):
        """以分片方式模拟真实 RAG 服务，用于验证 SSE 编码、增量展示和持久化时机。"""
        self.stream_asked.append({"question": question, "knowledge_base_id": knowledge_base_id, "history": history or [], "top_k": top_k})
        if self.stream_error:
            raise self.stream_error
        sources = [
            {
                "index": 1,
                "knowledge_base_id": knowledge_base_id,
                "document_id": 1,
                "title": "费用报销规范",
                "category": "财务制度",
                "chunk_index": 0,
                "source": "费用报销规范.md",
                "relevance": 0.93,
                "excerpt": "费用应在发生后 30 天内提交报销。",
            }
        ]
        yield "sources", {"sources": sources, "answered_by": "qwen3:8b"}
        chunks = ["根据制度，", f"{question} 的答案是", "按流程办理。[资料1]"]
        for chunk in chunks:
            yield "token", {"content": chunk}
            if self.stream_error_after_tokens:
                raise self.stream_error_after_tokens
        answer = "".join(chunks)
        yield "complete", {"answer": answer, "sources": sources, "answered_by": "qwen3:8b"}


def login_headers(client, username: str, password: str = "123456") -> dict:
    """调用真实登录接口并返回带 Bearer 令牌的请求头。"""
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.get_json()
    token = response.get_json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def app(tmp_path):
    """创建独立 Flask 应用、三组测试账号与假 RAG 服务。"""
    config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SQLALCHEMY_ENGINE_OPTIONS": {},
        "SECRET_KEY": "pytest-secret",
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "MARKDOWN_FOLDER": str(tmp_path / "markdown"),
        "CHROMA_DIR": str(tmp_path / "chroma"),
        "MAX_UPLOAD_MB": 10,
        "JWT_EXPIRE_HOURS": 24,
        "CORS_ORIGINS": ["*"],
    }
    app = create_app(config)
    fake_rag = FakeRAGService()
    app.extensions["rag_service"] = fake_rag

    with app.app_context():
        db.create_all()
        db.session.add_all(
            [
                User(id=1, username="admin", password_hash=md5_password("123456"), display_name="系统管理员", role="admin"),
                User(id=2, username="user", password_hash=md5_password("123456"), display_name="林晓雨", role="user"),
                User(id=3, username="zhangwei", password_hash=md5_password("123456"), display_name="张伟", role="user"),
            ]
        )
        db.session.flush()
        db.session.add(KnowledgeBase(id=1, name="企业制度知识库", description="默认测试知识库", collection_name="kb_1", created_by=1))
        db.session.commit()

    app.fake_rag = fake_rag
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """返回 Flask 测试客户端。"""
    return app.test_client()


@pytest.fixture()
def admin_headers(client):
    """返回管理员身份请求头。"""
    return login_headers(client, "admin")


@pytest.fixture()
def user_headers(client):
    """返回普通用户身份请求头。"""
    return login_headers(client, "user")

