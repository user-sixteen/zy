"""使用真实 Chroma 集合与 LangChain LCEL，验证 RAGService 核心链路。"""

from __future__ import annotations

import math

import pytest
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel

import services.rag_service as rag_module
from services.rag_service import RAGService


class DeterministicEmbeddings(Embeddings):
    """把字符哈希到固定维度并向量的轻量嵌入器，用于离线验证 Chroma 读写。"""

    def __init__(self, dimensions: int = 192):
        """设置向量维度。"""
        self.dimensions = dimensions

    def _embed(self, text: str) -> list[float]:
        """按字符累计词频并做 L2 归一化，使相近文本具有更高余弦相似度。"""
        vector = [0.0] * self.dimensions
        for character in text:
            vector[ord(character) % self.dimensions] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """批量生成文档向量。"""
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """生成查询向量。"""
        return self._embed(text)


@pytest.fixture()
def rag(tmp_path, monkeypatch):
    """用离线嵌入器与假对话模型构造真实的 RAGService 和持久化 Chroma。"""
    monkeypatch.setattr(rag_module, "OllamaEmbeddings", lambda **kwargs: DeterministicEmbeddings())
    monkeypatch.setattr(
        rag_module,
        "ChatOllama",
        lambda **kwargs: FakeListChatModel(responses=["费用应在发生后 30 天内提交报销，最迟不超过次年 1 月 10 日。[资料1]"]),
    )
    config = {
        "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
        "CHROMA_DIR": str(tmp_path / "chroma"),
        "EMBEDDING_MODEL": "qwen3-embedding:4b",
        "LLM_MODEL": "qwen3:8b",
        "LLM_TEMPERATURE": 0.2,
        "LLM_THINKING": False,
        "CHUNK_SIZE": 55,
        "CHUNK_OVERLAP": 8,
        "RETRIEVE_TOP_K": 3,
        "MIN_RELEVANCE": 0.01,
    }
    return RAGService(config)


def test_split_ingest_retrieve_answer_and_delete(rag):
    """文档经切分嵌入后可被余弦检索，LCEL 链路生成带来源回答，删除后集合清空。"""
    assert rag.has_documents(1) is False
    empty = rag.ask("费用什么时候报销？", knowledge_base_id=1)
    assert empty["answered_by"] == "fallback"
    assert empty["sources"] == []

    text = (
        "费用报销规范。所有因公费用应在发生后 30 天内提交报销，跨年度费用最迟不得晚于次年 1 月 10 日。\n\n"
        "信息安全规范。员工密码至少 12 位，不得共享账号，发现异常应立即报告。"
    )
    count = rag.ingest_document(42, 1, text, {"title": "费用报销规范", "category": "财务制度", "source": "费用报销规范.md"})
    assert count >= 2
    assert rag.has_documents(1) is True

    raw = rag._get_vector_store(1).get(where={"document_id": 42}, include=["documents", "metadatas"])
    assert len(raw["ids"]) == count
    assert raw["ids"][0] == "doc-42-chunk-0"
    assert raw["metadatas"][0]["title"] == "费用报销规范"
    assert "document_id" in raw["metadatas"][0]
    assert raw["metadatas"][0]["knowledge_base_id"] == 1

    result = rag.ask("费用应在多少天内提交报销？", knowledge_base_id=1, history=[{"role": "user", "content": "你好"}])
    assert "30 天内" in result["answer"]
    assert result["answered_by"] == "qwen3:8b"
    assert result["sources"]
    top = result["sources"][0]
    assert top["document_id"] == 42
    assert top["knowledge_base_id"] == 1
    assert top["title"] == "费用报销规范"
    assert 0 <= top["relevance"] <= 1
    assert "30 天内" in top["excerpt"]

    removed = rag.delete_document(42, 1)
    assert removed == count
    assert rag.has_documents(1) is False
    assert rag.delete_document(42, 1) == 0


def test_low_relevance_query_uses_deterministic_fallback(rag):
    """有向量但问题完全不相关、低于阈值时，不调用大模型而直接返回保守兜底。"""
    rag.ingest_document(7, 1, "年假申请需要提前在 OA 提交并由主管审批。", {"title": "休假制度", "category": "规章制度"})
    rag.min_relevance = 0.99
    result = rag.ask("量子计算机的散热方案是什么？", knowledge_base_id=1)
    assert result["answered_by"] == "fallback"
    assert result["sources"] == []
    assert "没有找到足够相关" in result["answer"]


def test_collections_are_isolated_by_knowledge_base_id(rag):
    """不同知识库应使用 kb_{id} 独立 collection，检索与删除互不影响。"""
    rag.ensure_collection(1)
    rag.ensure_collection(2)
    rag.ingest_document(11, 1, "上海出差住宿费每晚最多报销 600 元。", {"title": "费用报销规范", "category": "财务制度"})
    rag.ingest_document(22, 2, "研发密码至少 12 位，禁止共享账号。", {"title": "信息安全手册", "category": "信息安全"})

    store_one = rag._get_vector_store(1)
    store_two = rag._get_vector_store(2)
    assert store_one._collection.name == "kb_1"
    assert store_two._collection.name == "kb_2"
    assert rag.has_documents(1) and rag.has_documents(2)
    assert rag.has_documents(3) is False

    kb1_sources = rag.retrieve("上海住宿费报销多少", knowledge_base_id=1)
    kb2_sources = rag.retrieve("研发密码有什么要求", knowledge_base_id=2)
    assert kb1_sources and {item["document_id"] for item in kb1_sources} == {11}
    assert kb2_sources and {item["document_id"] for item in kb2_sources} == {22}
    assert all(item["knowledge_base_id"] == 1 for item in kb1_sources)
    assert all(item["knowledge_base_id"] == 2 for item in kb2_sources)

    assert rag.delete_document(11, 1) >= 1
    assert rag.has_documents(1) is False
    assert rag.has_documents(2) is True
    assert len(store_two.get(include=[])["ids"]) == 1


def test_stream_ask_yields_sources_incremental_tokens_and_complete(rag):
    """真实 LCEL stream 应逐块产出文本，并在末尾给出完整答案供路由层持久化。"""
    rag.ingest_document(52, 1, "费用报销应当在费用发生后 30 天内提交。", {"title": "费用报销规范", "category": "财务制度"})
    events = list(rag.stream_ask("费用报销多久内提交？", knowledge_base_id=1))
    assert [name for name, _ in events[:2]] == ["sources", "token"]
    assert events[-1][0] == "complete"
    tokens = "".join(payload["content"] for name, payload in events if name == "token")
    assert tokens == events[-1][1]["answer"]
    assert "30 天内" in tokens
    assert events[-1][1]["sources"][0]["document_id"] == 52

