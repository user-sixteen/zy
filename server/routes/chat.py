"""智能问答接口：会话管理、多轮历史读取与 RAG 提问。"""

from __future__ import annotations

from time import perf_counter
import json
import logging

from flask import Blueprint, Response, g, request, stream_with_context

from extensions import db
from models import Conversation, KnowledgeBase, Message, utcnow
from services.rag_service import RAGError, get_rag_service
from utils.errors import ApiError
from utils.responses import success
from utils.security import login_required


chat_bp = Blueprint("chat", __name__, url_prefix="/api/chat")
logger = logging.getLogger(__name__)


def _sse_event(event: str, payload: dict) -> str:
    """按 Server-Sent Events 规范编码单个事件，使用紧凑 JSON 减少传输开销。"""
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {data}\n\n"


def _generation_error_message(error: RAGError) -> str:
    """把 RAGError 的发生阶段转换为可操作的中文提示。"""
    messages = {
        "retrieval": "知识库检索失败，请确认 Ollama 已启动且嵌入模型 qwen3-embedding:4b 可用",
        "generation": "回答生成失败，请确认 Ollama 已启动且对话模型 qwen3:8b 可用",
    }
    return messages.get(error.stage, "知识库服务暂时不可用")


def _owned_conversation(conversation_id: int) -> Conversation:
    """只允许访问自己的会话；对不存在或他人会话统一返回 404，避免泄露编号。"""
    conversation = Conversation.query.filter_by(id=conversation_id, user_id=g.current_user.id).first()
    if conversation is None:
        raise ApiError("会话不存在或已被删除", 404)
    return conversation


def _make_title(question: str) -> str:
    """用首个问题生成简短会话标题，并限制在数据库字段长度内。"""
    single_line = " ".join(question.split())
    return single_line[:28] + ("…" if len(single_line) > 28 else "")


def _conversation_knowledge_base(conversation: Conversation | None, raw_value) -> KnowledgeBase:
    """确定本轮问答的目标知识库：旧会话沿用原知识库，新会话按请求选择，缺省使用首个知识库。"""
    requested_id = None
    if raw_value not in (None, ""):
        try:
            requested_id = int(raw_value)
        except (TypeError, ValueError):
            raise ApiError("知识库编号格式不正确", 400) from None

    if conversation is not None:
        if requested_id is not None and requested_id != conversation.knowledge_base_id:
            raise ApiError("该会话属于其他知识库，请开启新对话后再切换知识库", 400)
        return conversation.knowledge_base

    if requested_id is None:
        base = KnowledgeBase.query.order_by(KnowledgeBase.id.asc()).first()
        if base is None:
            raise ApiError("还没有可用知识库，请先由管理员创建知识库", 400)
        return base
    base = db.session.get(KnowledgeBase, requested_id)
    if base is None:
        raise ApiError("所选知识库不存在或已被删除", 404)
    return base


@chat_bp.get("/conversations")
@login_required
def list_conversations():
    """按最近更新时间倒序返回当前用户的历史会话与消息数量。"""
    conversations = (
        Conversation.query.filter_by(user_id=g.current_user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .all()
    )
    return success([conversation.to_dict() for conversation in conversations])


@chat_bp.get("/conversations/<int:conversation_id>/messages")
@login_required
def conversation_messages(conversation_id: int):
    """读取指定会话的完整消息时间线，用于刷新页面或切换历史会话。"""
    conversation = _owned_conversation(conversation_id)
    return success(
        {
            "conversation": conversation.to_dict(include_count=False),
            "messages": [message.to_dict() for message in conversation.messages],
        }
    )


@chat_bp.delete("/conversations/<int:conversation_id>")
@login_required
def delete_conversation(conversation_id: int):
    """删除当前用户的一条会话及其全部消息。"""
    conversation = _owned_conversation(conversation_id)
    db.session.delete(conversation)
    db.session.commit()
    return success({"id": conversation_id}, "会话已删除")


@chat_bp.post("/ask")
@login_required
def ask_question():
    """调用 RAG 服务回答问题，并把本轮用户问题、助手回答、引用来源与耗时写入 MySQL。"""
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("question", "")).strip()
    if not question:
        raise ApiError("请输入你想咨询的问题", 400)
    if len(question) > 1000:
        raise ApiError("问题不能超过 1000 个字符，请精简后重试", 400)

    conversation = None
    raw_conversation_id = payload.get("conversation_id")
    if raw_conversation_id not in (None, ""):
        try:
            conversation_id = int(raw_conversation_id)
        except (TypeError, ValueError):
            raise ApiError("会话编号格式不正确", 400) from None
        conversation = _owned_conversation(conversation_id)

    knowledge_base = _conversation_knowledge_base(conversation, payload.get("knowledge_base_id"))

    history = []
    if conversation is not None:
        recent = (
            Message.query.filter_by(conversation_id=conversation.id)
            .order_by(Message.id.desc())
            .limit(6)
            .all()
        )
        history = [{"role": item.role, "content": item.content} for item in reversed(recent)]

    started_at = perf_counter()
    try:
        result = get_rag_service().ask(
            question, knowledge_base_id=knowledge_base.id, history=history
        )
    except RAGError as error:
        messages = {
            "retrieval": "知识库检索失败，请确认 Ollama 已启动且嵌入模型 qwen3-embedding:4b 可用",
            "generation": "回答生成失败，请确认 Ollama 已启动且对话模型 qwen3:8b 可用",
        }
        raise ApiError(messages.get(error.stage, "知识库服务暂时不可用"), 503) from None
    latency_ms = max(1, int((perf_counter() - started_at) * 1000))

    if conversation is None:
        conversation = Conversation(
            user_id=g.current_user.id,
            knowledge_base_id=knowledge_base.id,
            title=_make_title(question),
        )
        db.session.add(conversation)
        db.session.flush()
    conversation.updated_at = utcnow()

    user_message = Message(conversation_id=conversation.id, role="user", content=question)
    assistant_message = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=result["answer"],
        sources=result["sources"],
        latency_ms=latency_ms,
    )
    db.session.add_all([user_message, assistant_message])
    db.session.commit()

    return success(
        {
            "conversation_id": conversation.id,
            "conversation_title": conversation.title,
            "knowledge_base_id": knowledge_base.id,
            "knowledge_base_name": knowledge_base.name,
            "answer": assistant_message.content,
            "sources": assistant_message.sources or [],
            "latency_ms": latency_ms,
            "answered_by": result["answered_by"],
            "messages": [user_message.to_dict(), assistant_message.to_dict()],
        }
    )


@chat_bp.post("/ask/stream")
@login_required
def ask_question_stream():
    """SSE 流式问答：先推送检索来源，再逐 token 推送回答，完成持久化后发送 done。"""
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("question", "")).strip()
    if not question:
        raise ApiError("请输入你想咨询的问题", 400)
    if len(question) > 1000:
        raise ApiError("问题不能超过 1000 个字符，请精简后重试", 400)

    conversation = None
    raw_conversation_id = payload.get("conversation_id")
    if raw_conversation_id not in (None, ""):
        try:
            conversation_id = int(raw_conversation_id)
        except (TypeError, ValueError):
            raise ApiError("会话编号格式不正确", 400) from None
        conversation = _owned_conversation(conversation_id)

    knowledge_base = _conversation_knowledge_base(conversation, payload.get("knowledge_base_id"))
    history = []
    if conversation is not None:
        recent = (
            Message.query.filter_by(conversation_id=conversation.id)
            .order_by(Message.id.desc())
            .limit(6)
            .all()
        )
        history = [{"role": item.role, "content": item.content} for item in reversed(recent)]

    # 在进入生成器前固定请求上下文值，响应流期间继续使用 stream_with_context。
    user_id = g.current_user.id
    started_at = perf_counter()

    def event_stream():
        """生成 SSE 帧；只有完整生成结束才原子写入会话与两条消息。"""
        result = None
        try:
            # 注释心跳立即发送响应头，让浏览器先结束“连接服务器”等待状态。
            yield ": connected\n\n"
            for event_name, event_payload in get_rag_service().stream_ask(
                question, knowledge_base_id=knowledge_base.id, history=history
            ):
                if event_name == "complete":
                    # complete 是服务内部完成信号；持久化成功后统一发送对外的 done 事件。
                    result = event_payload
                    continue
                yield _sse_event(event_name, event_payload)
            if result is None:
                raise RAGError("模型流意外结束", "generation")

            latency_ms = max(1, int((perf_counter() - started_at) * 1000))
            active_conversation = conversation
            if active_conversation is None:
                active_conversation = Conversation(
                    user_id=user_id,
                    knowledge_base_id=knowledge_base.id,
                    title=_make_title(question),
                )
                db.session.add(active_conversation)
                db.session.flush()
            active_conversation.updated_at = utcnow()

            user_message = Message(conversation_id=active_conversation.id, role="user", content=question)
            assistant_message = Message(
                conversation_id=active_conversation.id,
                role="assistant",
                content=result["answer"],
                sources=result["sources"],
                latency_ms=latency_ms,
            )
            db.session.add_all([user_message, assistant_message])
            db.session.commit()
            yield _sse_event(
                "done",
                {
                    "conversation_id": active_conversation.id,
                    "conversation_title": active_conversation.title,
                    "knowledge_base_id": knowledge_base.id,
                    "knowledge_base_name": knowledge_base.name,
                    "answer": assistant_message.content,
                    "sources": assistant_message.sources or [],
                    "latency_ms": latency_ms,
                    "answered_by": result["answered_by"],
                    "messages": [user_message.to_dict(), assistant_message.to_dict()],
                },
            )
        except RAGError as error:
            db.session.rollback()
            logger.warning("流式问答失败：%s", error)
            yield _sse_event("error", {"message": _generation_error_message(error), "code": 503})
        except Exception:
            db.session.rollback()
            logger.exception("流式问答发生未预期异常")
            yield _sse_event("error", {"message": "回答生成中断，请稍后重试", "code": 500})

    response = Response(stream_with_context(event_stream()), content_type="text/event-stream; charset=utf-8")
    response.headers["Cache-Control"] = "no-cache, no-transform"
    response.headers["X-Accel-Buffering"] = "no"
    response.headers["Connection"] = "keep-alive"
    return response

