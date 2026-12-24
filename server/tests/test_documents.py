"""知识文档上传、列表权限、失败落库与删除清理测试。"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from extensions import db
from models import Document


def upload(client, headers, filename: str, content: bytes, title: str = "", category: str = "规章制度"):
    """构造 multipart 请求上传文档，减少各测试中的重复代码。"""
    data = {"file": (BytesIO(content), filename), "title": title, "category": category}
    return client.post("/api/documents", data=data, headers=headers, content_type="multipart/form-data")


def test_upload_text_document_and_ingest(client, admin_headers, app):
    """管理员上传 TXT 后应落盘、调用切分入库并返回就绪文档。"""
    response = upload(client, admin_headers, "报销制度.txt", "费用应在发生后 30 天内报销。".encode("utf-8"), title="差旅报销制度", category="财务制度")
    assert response.status_code == 201
    document = response.get_json()["data"]
    assert document["title"] == "差旅报销制度"
    assert document["status"] == "ready"
    assert document["chunk_count"] == 3
    assert document["file_ext"] == "txt"

    assert len(app.fake_rag.ingested) == 1
    call = app.fake_rag.ingested[0]
    assert call["text"].startswith("费用应在")
    assert call["metadata"] == {"title": "差旅报销制度", "category": "财务制度", "source": "报销制度.txt"}
    stored_files = list((Path(app.config["UPLOAD_FOLDER"])).iterdir())
    assert len(stored_files) == 1
    assert stored_files[0].read_bytes().decode("utf-8") == "费用应在发生后 30 天内报销。"


def test_upload_markdown_pdf_validation_and_fallback_title(client, admin_headers, app):
    """Markdown 可正常上传，非法格式与空文件会被拒绝，标题缺省取文件名。"""
    ok = upload(client, admin_headers, "员工手册.md", "# 手册\n\n欢迎加入。".encode("utf-8"), title="", category="")
    assert ok.status_code == 201
    assert ok.get_json()["data"]["title"] == "员工手册"
    assert ok.get_json()["data"]["category"] == "未分类"

    bad_ext = upload(client, admin_headers, "程序.exe", b"MZ")
    assert bad_ext.status_code == 400
    assert "仅支持" in bad_ext.get_json()["message"]

    empty = upload(client, admin_headers, "空白.txt", b" \n\t ")
    assert empty.status_code == 400
    assert "没有从文件中提取到文字" in empty.get_json()["message"]

    too_long = upload(client, admin_headers, "long.txt", b"abc", title="标" * 101)
    assert too_long.status_code == 400
    assert len(app.fake_rag.ingested) == 1


def test_failed_ingestion_is_persisted_and_hidden_from_users(client, admin_headers, user_headers, app):
    """Ollama 异常时文档标记 failed 并返回 503；普通用户只看到 ready 文档。"""
    app.fake_rag.ingest_error = RuntimeError("Ollama connection refused")
    response = upload(client, admin_headers, "规范.md", "# 规范\n内容".encode("utf-8"), title="失败文档")
    assert response.status_code == 503
    failed = response.get_json()["data"]
    assert failed["status"] == "failed"
    assert failed["chunk_count"] == 0
    assert "已保存" in response.get_json()["message"]

    app.fake_rag.ingest_error = None
    good = upload(client, admin_headers, "规范.md", "# 规范\n内容".encode("utf-8"), title="成功文档")
    assert good.status_code == 201

    admin_list = client.get("/api/documents?status=failed", headers=admin_headers).get_json()["data"]
    assert admin_list["total"] == 1
    assert admin_list["items"][0]["title"] == "失败文档"

    user_list = client.get("/api/documents?status=failed", headers=user_headers).get_json()["data"]
    assert user_list["total"] == 1
    assert user_list["items"][0]["title"] == "成功文档"
    assert user_list["items"][0]["status"] == "ready"


def test_document_search_filter_and_pagination(client, admin_headers, app):
    """管理员可按关键词、分类、状态组合筛选，并分页查看结果。"""
    for index in range(9):
        response = upload(client, admin_headers, f"policy-{index}.txt", f"规则内容 {index}".encode("utf-8"), title=f"制度文件 {index}", category="规章制度" if index % 2 == 0 else "财务制度")
        assert response.status_code == 201

    first_page = client.get("/api/documents?page=1&page_size=4", headers=admin_headers).get_json()["data"]
    assert first_page["total"] == 9
    assert first_page["pages"] == 3
    assert len(first_page["items"]) == 4
    assert set(first_page["categories"]) == {"财务制度", "规章制度"}

    filtered = client.get("/api/documents?keyword=制度文件&category=财务制度&status=ready", headers=admin_headers).get_json()["data"]
    assert filtered["total"] == 4
    assert all(item["title"] and item["category"] == "财务制度" for item in filtered["items"])


def test_delete_removes_vectors_database_and_file(client, admin_headers, app):
    """删除就绪文档应同时清理 Chroma 和磁盘文件；重复删除返回 404。"""
    created = upload(client, admin_headers, "待删除.txt", b"temporary knowledge", title="待删除文档").get_json()["data"]
    with app.app_context():
        stored_name = db.session.get(Document, created["id"]).stored_name
    file_path = Path(app.config["UPLOAD_FOLDER"]) / stored_name
    assert file_path.exists()

    response = client.delete(f"/api/documents/{created['id']}", headers=admin_headers)
    assert response.status_code == 200
    assert app.fake_rag.deleted == [(created["id"], 1)]
    assert not file_path.exists()
    with app.app_context():
        assert db.session.get(Document, created["id"]) is None

    again = client.delete(f"/api/documents/{created['id']}", headers=admin_headers)
    assert again.status_code == 404


def test_admin_and_user_can_preview_ready_document_content(client, admin_headers, user_headers, app):
    """已就绪文档的提取正文应同时允许管理员与普通用户只读预览。"""
    original = "# 报销规范\n\n发票抬头必须为公司全称，费用应在 30 天内报销。"
    created = upload(client, admin_headers, "报销规范.md", original.encode("utf-8"), title="报销规范", category="财务制度").get_json()["data"]

    admin_preview = client.get(f"/api/documents/{created['id']}/content", headers=admin_headers)
    assert admin_preview.status_code == 200
    admin_data = admin_preview.get_json()["data"]
    assert admin_data["content"] == original
    assert admin_data["char_count"] == len(original)
    assert admin_data["document"]["title"] == "报销规范"

    user_preview = client.get(f"/api/documents/{created['id']}/content", headers=user_headers)
    assert user_preview.status_code == 200
    assert user_preview.get_json()["data"]["content"] == original


def test_admin_only_can_preview_failed_document_content(client, admin_headers, user_headers, app):
    """管理员可检查向量化失败文档的原始正文，普通用户不能读取未就绪文档。"""
    app.fake_rag.ingest_error = RuntimeError("embed failed")
    created = upload(client, admin_headers, "失败文档.txt", "可用于排查问题的正文".encode("utf-8"), title="失败文档").get_json()["data"]

    admin_preview = client.get(f"/api/documents/{created['id']}/content", headers=admin_headers)
    assert admin_preview.status_code == 200
    assert admin_preview.get_json()["data"]["content"] == "可用于排查问题的正文"
    assert admin_preview.get_json()["data"]["document"]["status"] == "failed"

    user_preview = client.get(f"/api/documents/{created['id']}/content", headers=user_headers)
    assert user_preview.status_code == 404


def test_preview_requires_login_and_existing_document(client, admin_headers):
    """未登录或文档不存在时，内容预览接口不会泄露正文。"""
    assert client.get("/api/documents/1/content").status_code == 401
    assert client.get("/api/documents/99999/content", headers=admin_headers).status_code == 404


def test_delete_failed_document_skips_vector_cleanup(client, admin_headers, app):
    """向量化失败时应先尽力清理残留片段，之后删除失败记录不再重复访问 Chroma。"""
    app.fake_rag.ingest_error = RuntimeError("embed failed")
    created = upload(client, admin_headers, "broken.txt", b"some content", title="坏文档").get_json()["data"]
    assert app.fake_rag.deleted == [(created["id"], 1)]
    response = client.delete(f"/api/documents/{created['id']}", headers=admin_headers)
    assert response.status_code == 200
    assert app.fake_rag.deleted == [(created["id"], 1)]

