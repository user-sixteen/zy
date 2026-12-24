"""多知识库接口测试：创建权限、collection 命名、文档归属与问答知识库隔离。"""

from __future__ import annotations

from io import BytesIO

from extensions import db
from models import Conversation, Document, KnowledgeBase


def test_list_and_create_knowledge_base_with_isolated_collection(client, admin_headers, user_headers, app):
    """默认知识库可查询，普通用户不能创建，管理员创建时生成 kb_{id} collection。"""
    listed = client.get("/api/knowledge-bases", headers=user_headers)
    assert listed.status_code == 200
    default = listed.get_json()["data"]
    assert len(default) == 1
    assert default[0]["name"] == "企业制度知识库"
    assert default[0]["collection_name"] == "kb_1"
    assert default[0]["document_count"] == 0

    forbidden = client.post("/api/knowledge-bases", headers=user_headers, json={"name": "研发知识库"})
    assert forbidden.status_code == 403

    created = client.post(
        "/api/knowledge-bases",
        headers=admin_headers,
        json={"name": "研发知识库", "description": "接口文档、架构规范与研发流程"},
    )
    assert created.status_code == 201
    data = created.get_json()["data"]
    assert data["id"] == 2
    assert data["collection_name"] == "kb_2"
    assert data["description"].startswith("接口文档")
    assert app.fake_rag.ensured == [2]

    duplicate = client.post("/api/knowledge-bases", headers=admin_headers, json={"name": "研发知识库"})
    assert duplicate.status_code == 409
    assert client.post("/api/knowledge-bases", headers=admin_headers, json={"name": "  "}).status_code == 400
    assert client.post("/api/knowledge-bases", headers=admin_headers, json={"name": "字" * 81}).status_code == 400


def test_upload_and_list_documents_are_scoped_to_selected_knowledge_base(client, admin_headers, user_headers, app):
    """上传到第二个知识库的文档只出现在该库列表中，并携带 knowledge_base_id 交给独立 collection。"""
    second = client.post("/api/knowledge-bases", headers=admin_headers, json={"name": "研发知识库"}).get_json()["data"]
    response = client.post(
        "/api/documents",
        data={"file": (BytesIO(b"# API Guide\n\nREST endpoint naming rules."), "api.md"), "title": "接口规范", "category": "技术文档", "knowledge_base_id": str(second["id"])},
        headers=admin_headers,
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    created = response.get_json()["data"]
    assert created["knowledge_base_id"] == second["id"]
    assert created["knowledge_base_name"] == "研发知识库"
    assert app.fake_rag.ingested[0]["knowledge_base_id"] == second["id"]

    kb2_docs = client.get(f"/api/documents?knowledge_base_id={second['id']}", headers=user_headers).get_json()["data"]
    assert kb2_docs["total"] == 1
    assert kb2_docs["items"][0]["title"] == "接口规范"
    assert kb2_docs["knowledge_base_id"] == second["id"]

    kb1_docs = client.get("/api/documents?knowledge_base_id=1", headers=admin_headers).get_json()["data"]
    assert kb1_docs["total"] == 0
    assert client.get("/api/documents?knowledge_base_id=999", headers=admin_headers).status_code == 404

    deleted = client.delete(f"/api/documents/{created['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    assert app.fake_rag.deleted == [(created["id"], second["id"])]
    with app.app_context():
        assert db.session.get(Document, created["id"]) is None
        assert db.session.get(KnowledgeBase, second["id"]).collection_name == "kb_2"


def test_chat_uses_and_persists_selected_knowledge_base(client, user_headers, admin_headers, app):
    """新会话应把所选知识库传给 RAG 并持久化，后续追问不能悄悄切换到另一个知识库。"""
    second = client.post("/api/knowledge-bases", headers=admin_headers, json={"name": "研发知识库"}).get_json()["data"]
    first = client.post(
        "/api/chat/ask",
        headers=user_headers,
        json={"question": "API 命名规范是什么？", "knowledge_base_id": second["id"]},
    )
    assert first.status_code == 200
    data = first.get_json()["data"]
    assert data["knowledge_base_id"] == second["id"]
    assert data["knowledge_base_name"] == "研发知识库"
    assert data["sources"][0]["knowledge_base_id"] == second["id"]
    assert app.fake_rag.asked[0]["knowledge_base_id"] == second["id"]

    with app.app_context():
        conversation = db.session.get(Conversation, data["conversation_id"])
        assert conversation.knowledge_base_id == second["id"]

    conversations = client.get("/api/chat/conversations", headers=user_headers).get_json()["data"]
    assert conversations[0]["knowledge_base_name"] == "研发知识库"

    mismatch = client.post(
        "/api/chat/ask",
        headers=user_headers,
        json={"question": "继续追问", "conversation_id": data["conversation_id"], "knowledge_base_id": 1},
    )
    assert mismatch.status_code == 400
    assert "其他知识库" in mismatch.get_json()["message"]
    assert len(app.fake_rag.asked) == 1

    follow_up = client.post(
        "/api/chat/ask",
        headers=user_headers,
        json={"question": "再举一个例子", "conversation_id": data["conversation_id"]},
    )
    assert follow_up.status_code == 200
    assert app.fake_rag.asked[1]["knowledge_base_id"] == second["id"]

