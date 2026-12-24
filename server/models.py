"""MySQL 数据模型：用户、知识文档、会话与消息。"""

from __future__ import annotations

from datetime import datetime, timezone

from extensions import db


def utcnow() -> datetime:
    """返回不带时区信息的 UTC 时间，便于 MySQL DATETIME 存储。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_iso(value: datetime | None) -> str | None:
    """把数据库中的 UTC 时间序列化为带 Z 后缀的 ISO 字符串。"""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class User(db.Model):
    """系统用户：通过 role 字段区分管理员 admin 与普通用户 user。"""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(32), nullable=False)
    display_name = db.Column(db.String(50), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user", index=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_login_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    documents = db.relationship("Document", back_populates="uploader", lazy="select")
    conversations = db.relationship(
        "Conversation", back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    created_knowledge_bases = db.relationship("KnowledgeBase", back_populates="creator", lazy="select")

    def to_dict(self) -> dict:
        """转换为前端需要的公开字段，绝不返回密码摘要。"""
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "is_active": self.is_active,
            "last_login_at": to_iso(self.last_login_at),
            "created_at": to_iso(self.created_at),
        }


class KnowledgeBase(db.Model):
    """知识库：每个知识库拥有独立的 Chroma collection，文档与问答按库隔离。"""

    __tablename__ = "knowledge_bases"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    name = db.Column(db.String(80), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=False, default="")
    collection_name = db.Column(db.String(100), unique=True, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    creator = db.relationship("User", back_populates="created_knowledge_bases", lazy="joined")
    documents = db.relationship("Document", back_populates="knowledge_base", lazy="select")

    def to_dict(self, include_stats: bool = False) -> dict:
        """序列化知识库；列表接口可附带文档数、就绪数与知识片段统计。"""
        data = {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "collection_name": self.collection_name,
            "created_by": self.created_by,
            "creator_name": self.creator.display_name if self.creator else "系统",
            "created_at": to_iso(self.created_at),
            "updated_at": to_iso(self.updated_at),
        }
        if include_stats:
            data["document_count"] = len(self.documents)
            data["ready_document_count"] = sum(1 for item in self.documents if item.status == "ready")
            data["chunk_count"] = sum(item.chunk_count for item in self.documents if item.status == "ready")
        return data


class Document(db.Model):
    """知识文档元数据；原文保存在磁盘，向量分块保存在 Chroma。"""

    __tablename__ = "documents"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    knowledge_base_id = db.Column(
        db.Integer, db.ForeignKey("knowledge_bases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title = db.Column(db.String(120), nullable=False, index=True)
    original_name = db.Column(db.String(255), nullable=False)
    stored_name = db.Column(db.String(255), nullable=False, unique=True)
    file_ext = db.Column(db.String(16), nullable=False)
    file_size = db.Column(db.Integer, nullable=False, default=0)
    category = db.Column(db.String(50), nullable=False, default="未分类", index=True)
    status = db.Column(db.String(20), nullable=False, default="processing", index=True)
    chunk_count = db.Column(db.Integer, nullable=False, default=0)
    error_message = db.Column(db.String(500), nullable=True)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    uploader = db.relationship("User", back_populates="documents", lazy="joined")
    knowledge_base = db.relationship("KnowledgeBase", back_populates="documents", lazy="joined")

    def to_dict(self) -> dict:
        """序列化文档信息，并附带上传者显示名称。"""
        return {
            "id": self.id,
            "knowledge_base_id": self.knowledge_base_id,
            "knowledge_base_name": self.knowledge_base.name if self.knowledge_base else "",
            "title": self.title,
            "original_name": self.original_name,
            "file_ext": self.file_ext,
            "file_size": self.file_size,
            "category": self.category,
            "status": self.status,
            "chunk_count": self.chunk_count,
            "error_message": self.error_message,
            "uploader_name": self.uploader.display_name if self.uploader else "系统",
            "created_at": to_iso(self.created_at),
            "updated_at": to_iso(self.updated_at),
        }


class Conversation(db.Model):
    """一次问答会话，归属于单个用户，并包含多条按时间排序的消息。"""

    __tablename__ = "conversations"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    knowledge_base_id = db.Column(
        db.Integer, db.ForeignKey("knowledge_bases.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title = db.Column(db.String(120), nullable=False, default="新对话")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow, index=True)

    user = db.relationship("User", back_populates="conversations")
    knowledge_base = db.relationship("KnowledgeBase", lazy="joined")
    messages = db.relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at, Message.id",
        lazy="select",
    )

    def to_dict(self, include_count: bool = True) -> dict:
        """序列化会话；列表接口可选择附带消息数量。"""
        data = {
            "id": self.id,
            "knowledge_base_id": self.knowledge_base_id,
            "knowledge_base_name": self.knowledge_base.name if self.knowledge_base else "",
            "title": self.title,
            "created_at": to_iso(self.created_at),
            "updated_at": to_iso(self.updated_at),
        }
        if include_count:
            data["message_count"] = len(self.messages)
        return data


class Message(db.Model):
    """会话中的一条消息；助手消息可附带召回来源与生成耗时。"""

    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    conversation_id = db.Column(
        db.Integer, db.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    sources = db.Column(db.JSON, nullable=True)
    latency_ms = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

    conversation = db.relationship("Conversation", back_populates="messages")

    def to_dict(self) -> dict:
        """序列化消息内容、引用来源和响应耗时。"""
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "role": self.role,
            "content": self.content,
            "sources": self.sources or [],
            "latency_ms": self.latency_ms,
            "created_at": to_iso(self.created_at),
        }

