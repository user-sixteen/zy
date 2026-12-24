"""管理员接口：首页统计数据与近期动态。"""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, current_app
from sqlalchemy import func

from extensions import db
from models import Conversation, Document, Message, User, utcnow
from utils.responses import success
from utils.security import admin_required


admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/dashboard")
@admin_required
def dashboard():
    """汇总首页指标、近 7 天提问趋势、文档分类与处理状态。"""
    today = utcnow().date()
    start_day = today - timedelta(days=6)

    user_count = User.query.count()
    document_count = Document.query.count()
    ready_count = Document.query.filter_by(status="ready").count()
    chunk_count = (
        db.session.query(func.coalesce(func.sum(Document.chunk_count), 0))
        .filter(Document.status == "ready")
        .scalar()
        or 0
    )
    conversation_count = Conversation.query.count()
    question_count = Message.query.filter_by(role="user").count()

    # 将提问时间加载到 Python 后按天聚合，兼容 MySQL 与测试用 SQLite。
    trend_map = {start_day + timedelta(days=offset): 0 for offset in range(7)}
    question_times = (
        db.session.query(Message.created_at)
        .filter(Message.role == "user", Message.created_at >= utcnow() - timedelta(days=7))
        .all()
    )
    for (created_at,) in question_times:
        if created_at.date() in trend_map:
            trend_map[created_at.date()] += 1
    trend = [
        {"date": day.isoformat(), "label": day.strftime("%m-%d"), "count": count}
        for day, count in trend_map.items()
    ]
    today_questions = trend_map[today]

    categories = (
        db.session.query(Document.category, func.count(Document.id))
        .filter(Document.status == "ready")
        .group_by(Document.category)
        .order_by(func.count(Document.id).desc())
        .all()
    )
    status_counts = dict(
        db.session.query(Document.status, func.count(Document.id)).group_by(Document.status).all()
    )
    recent_documents = Document.query.order_by(Document.created_at.desc()).limit(5).all()

    # 近 7 天发起过提问的活跃用户数，用于首页的辅助指标。
    active_user_count = (
        db.session.query(func.count(func.distinct(Conversation.user_id)))
        .join(Message, Message.conversation_id == Conversation.id)
        .filter(Message.role == "user", Message.created_at >= utcnow() - timedelta(days=7))
        .scalar()
        or 0
    )

    return success(
        {
            "metrics": {
                "user_count": user_count,
                "active_user_count": active_user_count,
                "document_count": document_count,
                "ready_document_count": ready_count,
                "chunk_count": int(chunk_count),
                "conversation_count": conversation_count,
                "question_count": question_count,
                "today_questions": today_questions,
            },
            "question_trend": trend,
            "category_distribution": [
                {"name": category, "value": count} for category, count in categories
            ],
            "document_status": {
                "ready": status_counts.get("ready", 0),
                "processing": status_counts.get("processing", 0),
                "failed": status_counts.get("failed", 0),
            },
            "recent_documents": [document.to_dict() for document in recent_documents],
            "system": {
                "llm_model": current_app.config["LLM_MODEL"],
                "embedding_model": current_app.config["EMBEDDING_MODEL"],
                "vector_store": "Chroma",
                "chunk_size": current_app.config["CHUNK_SIZE"],
                "top_k": current_app.config["RETRIEVE_TOP_K"],
            },
        }
    )

