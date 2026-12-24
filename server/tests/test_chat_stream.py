"""SSE 流式问答测试：事件顺序、增量分片、持久化时机、错误事件与会话归属。"""

from __future__ import annotations

import json

from extensions import db
from models import Conversation, Message
from services.rag_service import RAGError


def parse_sse(text: str) -> list[tuple[str, dict | None]]:
    """解析 text/event-stream 文本，忽略注释心跳并返回 (event, data) 列表。"""
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        block = block.strip()
        if not block or block.startswith(":"):
            continue
        event_name, raw_data = "message", []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                raw_data.append(line[5:].strip())
        events.append((event_name, json.loads("\n".join(raw_data)) if raw_data else None))
    return events


def test_stream_emits_sources_tokens_done_and_persists_atomically(client, user_headers, app):
    """完整流应按 sources → 多个 token → done 输出，并在完成后保存两条消息和来源。"""
    response = client.post(
        "/api/chat/ask/stream",
        headers=user_headers,
        json={"question": "费用应在多少天内报销？", "knowledge_base_id": 1},
    )
    assert response.status_code == 200
    assert response.content_type.startswith("text/event-stream")
    assert response.headers["Cache-Control"] == "no-cache, no-transform"
    assert response.headers["X-Accel-Buffering"] == "no"
    events = parse_sse(response.get_data(as_text=True))
    names = [name for name, _ in events]
    assert names[0] == "sources"
    assert names[1:-1] == ["token", "token", "token"]
    assert names[-1] == "done"

    sources = events[0][1]
    assert sources["sources"][0]["title"] == "费用报销规范"
    assert sources["answered_by"] == "qwen3:8b"
    streamed = "".join(payload["content"] for name, payload in events if name == "token")
    assert streamed == "根据制度，费用应在多少天内报销？ 的答案是按流程办理。[资料1]"
    assert events[1][1]["content"] == "根据制度，"

    done = events[-1][1]
    assert done["answer"] == streamed
    assert done["latency_ms"] >= 1
    assert done["conversation_id"] > 0
    assert done["messages"][0]["role"] == "user"
    assert done["messages"][1]["role"] == "assistant"
    assert done["messages"][1]["sources"][0]["relevance"] == 0.93
    with app.app_context():
        assert Conversation.query.count() == 1
        assert Message.query.count() == 2
        assert Message.query.filter_by(role="assistant").one().content == streamed


def test_stream_follow_up_reuses_history_and_ownership(client, user_headers, admin_headers, app):
    """携带会话编号追问时应把历史传给流式 RAG；其他账号不能向该会话追加消息。"""
    first = client.post("/api/chat/ask/stream", headers=user_headers, json={"question": "第一问", "knowledge_base_id": 1})
    conversation_id = parse_sse(first.get_data(as_text=True))[-1][1]["conversation_id"]

    second = client.post(
        "/api/chat/ask/stream",
        headers=user_headers,
        json={"question": "继续追问", "conversation_id": conversation_id},
    )
    assert [name for name, _ in parse_sse(second.get_data(as_text=True))][-1] == "done"
    history = app.fake_rag.stream_asked[1]["history"]
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert history[0]["content"] == "第一问"
    assert app.fake_rag.stream_asked[1]["knowledge_base_id"] == 1

    forbidden = client.post(
        "/api/chat/ask/stream",
        headers=admin_headers,
        json={"question": "越权追加", "conversation_id": conversation_id},
    )
    assert forbidden.status_code == 404
    with app.app_context():
        assert Message.query.count() == 4


def test_stream_error_before_tokens_returns_sse_error_without_database_writes(client, user_headers, app):
    """检索或模型启动失败时以 SSE error 事件返回可操作提示，不留下半截会话。"""
    app.fake_rag.stream_error = RAGError("embedding unavailable", "retrieval")
    response = client.post("/api/chat/ask/stream", headers=user_headers, json={"question": "测试失败", "knowledge_base_id": 1})
    events = parse_sse(response.get_data(as_text=True))
    assert len(events) == 1
    assert events[0][0] == "error"
    assert events[0][1]["code"] == 503
    assert "qwen3-embedding:4b" in events[0][1]["message"]
    with app.app_context():
        assert Conversation.query.count() == 0
        assert Message.query.count() == 0


def test_stream_error_after_partial_tokens_does_not_persist_partial_answer(client, user_headers, app):
    """已经输出部分 token 后中断，应发送 error 且不把不完整回答保存为正式历史。"""
    app.fake_rag.stream_error_after_tokens = RAGError("connection reset", "generation")
    response = client.post("/api/chat/ask/stream", headers=user_headers, json={"question": "中途断开", "knowledge_base_id": 1})
    events = parse_sse(response.get_data(as_text=True))
    assert [name for name, _ in events] == ["sources", "token", "error"]
    assert events[-1][1]["code"] == 503
    assert "qwen3:8b" in events[-1][1]["message"]
    with app.app_context():
        assert Conversation.query.count() == 0
        assert Message.query.count() == 0


def test_stream_validation_and_auth(client, user_headers):
    """流式接口沿用原有问题校验、登录和知识库校验，错误发生在 SSE 握手前。"""
    assert client.post("/api/chat/ask/stream", json={"question": "未登录"}).status_code == 401
    assert client.post("/api/chat/ask/stream", headers=user_headers, json={"question": "  "}).status_code == 400
    too_long = client.post("/api/chat/ask/stream", headers=user_headers, json={"question": "问" * 1001})
    assert too_long.status_code == 400
    bad_kb = client.post("/api/chat/ask/stream", headers=user_headers, json={"question": "你好", "knowledge_base_id": 999})
    assert bad_kb.status_code == 404

