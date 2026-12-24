"""认证、角色权限与管理员统计接口测试。"""

from __future__ import annotations

from datetime import timedelta

from extensions import db
from models import Conversation, Document, Message, User, utcnow
from utils.security import md5_password


def test_md5_matches_seed_password():
    """种子账号 123456 的摘要应与 database/init.sql 中保持一致。"""
    assert md5_password("123456") == "e10adc3949ba59abbe56e057f20f883e"


def test_login_me_and_wrong_password(client, app):
    """正确密码可登录并读取 /me，错误密码统一返回 401。"""
    response = client.post("/api/auth/login", json={"username": "admin", "password": "123456"})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["code"] == 0
    assert payload["data"]["user"]["role"] == "admin"
    assert "password_hash" not in payload["data"]["user"]
    assert payload["data"]["expires_in"] == 86400
    token = payload["data"]["token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.get_json()["data"]["username"] == "admin"

    wrong = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert wrong.status_code == 401
    assert wrong.get_json()["message"] == "用户名或密码错误"

    missing = client.post("/api/auth/login", json={"username": "admin"})
    assert missing.status_code == 400

    with app.app_context():
        assert db.session.get(User, 1).last_login_at is not None


def test_invalid_or_missing_token_is_rejected(client):
    """未携带令牌或令牌无效时不能访问受保护接口。"""
    assert client.get("/api/documents").status_code == 401
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert response.status_code == 401
    assert "失效" in response.get_json()["message"]


def test_disabled_user_cannot_login(client, app):
    """停用账号即便密码正确也不能登录。"""
    with app.app_context():
        user = db.session.get(User, 2)
        user.is_active = False
        db.session.commit()
    response = client.post("/api/auth/login", json={"username": "user", "password": "123456"})
    assert response.status_code == 403


def test_role_permissions(client, admin_headers, user_headers):
    """普通用户不能打开管理员工作台或上传文档，管理员可以通过。"""
    assert client.get("/api/admin/dashboard", headers=user_headers).status_code == 403
    assert client.get("/api/admin/dashboard", headers=admin_headers).status_code == 200
    upload = {"file": (__import__("io").BytesIO(b"hello"), "notes.txt")}
    forbidden = client.post("/api/documents", data=upload, headers=user_headers, content_type="multipart/form-data")
    assert forbidden.status_code == 403


def test_admin_dashboard_aggregates_real_database_records(client, admin_headers, app):
    """工作台应正确聚合用户、文档、知识片段、提问趋势与分类分布。"""
    with app.app_context():
        db.session.add_all(
            [
                Document(id=1, knowledge_base_id=1, title="报销规范", original_name="报销规范.md", stored_name="a.md", file_ext="md", file_size=120, category="财务制度", status="ready", chunk_count=4, uploaded_by=1, created_at=utcnow()),
                Document(id=2, knowledge_base_id=1, title="入职指引", original_name="入职指引.txt", stored_name="b.txt", file_ext="txt", file_size=80, category="入职培训", status="ready", chunk_count=2, uploaded_by=1, created_at=utcnow()),
                Document(id=3, knowledge_base_id=1, title="损坏文件", original_name="c.pdf", stored_name="c.pdf", file_ext="pdf", file_size=10, category="其他", status="failed", uploaded_by=1),
            ]
        )
        conversation = Conversation(id=1, user_id=2, knowledge_base_id=1, title="如何报销", created_at=utcnow(), updated_at=utcnow())
        db.session.add(conversation)
        db.session.flush()
        db.session.add_all(
            [
                Message(conversation_id=1, role="user", content="今天的问题", created_at=utcnow()),
                Message(conversation_id=1, role="assistant", content="今天的回答", created_at=utcnow() + timedelta(seconds=1)),
                Message(conversation_id=1, role="user", content="两天前的问题", created_at=utcnow() - timedelta(days=2)),
                Message(conversation_id=1, role="assistant", content="两天前的回答", created_at=utcnow() - timedelta(days=2) + timedelta(seconds=1)),
            ]
        )
        db.session.commit()

    response = client.get("/api/admin/dashboard", headers=admin_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]
    metrics = data["metrics"]
    assert metrics["user_count"] == 3
    assert metrics["document_count"] == 3
    assert metrics["ready_document_count"] == 2
    assert metrics["chunk_count"] == 6
    assert metrics["conversation_count"] == 1
    assert metrics["question_count"] == 2
    assert metrics["today_questions"] == 1
    assert metrics["active_user_count"] == 1
    assert len(data["question_trend"]) == 7
    assert sum(item["count"] for item in data["question_trend"]) == 2
    assert {item["name"]: item["value"] for item in data["category_distribution"]} == {"财务制度": 1, "入职培训": 1}
    assert data["document_status"] == {"ready": 2, "processing": 0, "failed": 1}
    assert data["system"]["llm_model"] == "qwen3:8b"
    assert data["recent_documents"][0]["title"] == "损坏文件"

