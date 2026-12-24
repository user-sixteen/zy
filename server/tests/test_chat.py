"""RAG 提问、历史会话、权限隔离与失败回滚测试。"""

from __future__ import annotations

from extensions import db
from models import Conversation, Message
from services.rag_service import RAGError


def test_ask_creates_conversation_and_persists_sources(client, user_headers, app):
    """首次提问自动创建会话，保存用户消息、助手回答、引用与耗时。"""
    response = client.post("/api/chat/ask", headers=user_headers, json={"question": "费用报销时限是多久？"})
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["conversation_id"] > 0
    assert data["conversation_title"] == "费用报销时限是多久？"
    assert data["sources"][0]["title"] == "费用报销规范"
    assert data["latency_ms"] >= 1
    assert data["messages"][0]["role"] == "user"
    assert data["messages"][1]["role"] == "assistant"
    assert data["messages"][1]["sources"][0]["relevance"] == 0.93

    with app.app_context():
        assert Conversation.query.count() == 1
        assert Message.query.count() == 2
        conversation = db.session.get(Conversation, data["conversation_id"])
        assert conversation.user_id == 2
        assert conversation.messages[0].content == "费用报销时限是多久？"


def test_follow_up_passes_history_and_lists_conversations(client, user_headers, app):
    """同一会话追问会把最近消息作为历史传给 RAG，列表按更新时间展示消息数。"""
    first = client.post("/api/chat/ask", headers=user_headers, json={"question": "差旅住宿怎么报销？"}).get_json()["data"]
    second = client.post(
        "/api/chat/ask",
        headers=user_headers,
        json={"question": "超出标准的部分呢？", "conversation_id": first["conversation_id"]},
    )
    assert second.status_code == 200
    history = app.fake_rag.asked[1]["history"]
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert history[0]["content"] == "差旅住宿怎么报销？"

    conversations = client.get("/api/chat/conversations", headers=user_headers).get_json()["data"]
    assert len(conversations) == 1
    assert conversations[0]["message_count"] == 4
    assert conversations[0]["title"] == "差旅住宿怎么报销？"

    detail = client.get(f"/api/chat/conversations/{first['conversation_id']}/messages", headers=user_headers).get_json()["data"]
    assert len(detail["messages"]) == 4
    assert [item["role"] for item in detail["messages"]] == ["user", "assistant", "user", "assistant"]


def test_long_question_title_is_truncated(client, user_headers):
    """新会话标题取问题前 28 个字符，并在截断时附加省略号。"""
    question = "请详细说明" + "公司差旅费用报销制度中关于住宿发票和审批流程的全部要求" * 2
    data = client.post("/api/chat/ask", headers=user_headers, json={"question": question}).get_json()["data"]
    assert len(data["conversation_title"]) == 29
    assert data["conversation_title"].endswith("…")


def test_users_cannot_read_or_delete_others_conversation(client, user_headers, admin_headers, app):
    """会话严格归属创建者，其他普通用户与管理员均不能读取或删除。"""
    created = client.post("/api/chat/ask", headers=user_headers, json={"question": "我的私人问题"}).get_json()["data"]
    conversation_id = created["conversation_id"]

    read = client.get(f"/api/chat/conversations/{conversation_id}/messages", headers=admin_headers)
    assert read.status_code == 404
    follow = client.post("/api/chat/ask", headers=admin_headers, json={"question": "继续", "conversation_id": conversation_id})
    assert follow.status_code == 404
    delete = client.delete(f"/api/chat/conversations/{conversation_id}", headers=admin_headers)
    assert delete.status_code == 404

    own_delete = client.delete(f"/api/chat/conversations/{conversation_id}", headers=user_headers)
    assert own_delete.status_code == 200
    with app.app_context():
        assert Conversation.query.count() == 0
        assert Message.query.count() == 0
    assert client.get("/api/chat/conversations", headers=user_headers).get_json()["data"] == []


def test_question_validation(client, user_headers, app):
    """空问题、超长问题和非法会话编号均返回 400，且不调用 RAG。"""
    assert client.post("/api/chat/ask", headers=user_headers, json={"question": "  "}).status_code == 400
    too_long = client.post("/api/chat/ask", headers=user_headers, json={"question": "问" * 1001})
    assert too_long.status_code == 400
    bad_id = client.post("/api/chat/ask", headers=user_headers, json={"question": "你好", "conversation_id": "abc"})
    assert bad_id.status_code == 400
    assert app.fake_rag.asked == []


def test_rag_failures_return_503_without_saving(client, user_headers, app):
    """检索或生成阶段失败时给出可操作的中文提示，不写入半截会话。"""
    app.fake_rag.answer_error = RAGError("connection refused", "retrieval")
    retrieve_failed = client.post("/api/chat/ask", headers=user_headers, json={"question": "测试检索"})
    assert retrieve_failed.status_code == 503
    assert "qwen3-embedding:4b" in retrieve_failed.get_json()["message"]

    app.fake_rag.answer_error = RAGError("model missing", "generation")
    generate_failed = client.post("/api/chat/ask", headers=user_headers, json={"question": "测试生成"})
    assert generate_failed.status_code == 503
    assert "qwen3:8b" in generate_failed.get_json()["message"]

    with app.app_context():
        assert Conversation.query.count() == 0
        assert Message.query.count() == 0

