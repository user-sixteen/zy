"""知识库管理接口：所有登录用户查看可用知识库，管理员创建知识库及独立向量集合。"""

from __future__ import annotations

import logging
import uuid

from flask import Blueprint, g, request

from extensions import db
from models import KnowledgeBase
from services.rag_service import get_rag_service
from utils.errors import ApiError
from utils.responses import success
from utils.security import admin_required, login_required


logger = logging.getLogger(__name__)
knowledge_bases_bp = Blueprint("knowledge_bases", __name__, url_prefix="/api/knowledge-bases")


@knowledge_bases_bp.get("")
@login_required
def list_knowledge_bases():
    """按编号返回全部知识库，并附带文档数、就绪数与片段数，默认知识库排在最前。"""
    bases = KnowledgeBase.query.order_by(KnowledgeBase.id.asc()).all()
    return success([base.to_dict(include_stats=True) for base in bases])


@knowledge_bases_bp.post("")
@admin_required
def create_knowledge_base():
    """管理员创建知识库；先用临时名落库取得自增 ID，再创建 kb_{id} 独立 Chroma collection。"""
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name", "")).strip()
    description = str(payload.get("description", "")).strip()
    if not name:
        raise ApiError("请输入知识库名称", 400)
    if len(name) > 80:
        raise ApiError("知识库名称不能超过 80 个字符", 400)
    if len(description) > 255:
        raise ApiError("知识库说明不能超过 255 个字符", 400)
    if KnowledgeBase.query.filter_by(name=name).first() is not None:
        raise ApiError("已存在同名知识库，请换一个名称", 409)

    base = KnowledgeBase(
        name=name,
        description=description,
        collection_name=f"pending-{uuid.uuid4().hex}",
        created_by=g.current_user.id,
    )
    db.session.add(base)
    try:
        db.session.flush()
        base.collection_name = get_rag_service().ensure_collection(base.id)
        db.session.commit()
    except Exception as error:
        db.session.rollback()
        logger.exception("创建知识库 %s 的向量集合失败", name)
        raise ApiError("知识库向量集合创建失败，请检查 Chroma 存储目录是否可写", 503) from error
    return success(base.to_dict(include_stats=True), "知识库创建成功", 201)

