"""已有项目的向量迁移脚本：把旧全局 collection 的向量复制到默认知识库 collection kb_1。"""

from __future__ import annotations

from pathlib import Path

import chromadb

from config import Config


LEGACY_COLLECTION = "enterprise_knowledge"
DEFAULT_COLLECTION = "kb_1"


def migrate_legacy_vectors() -> int:
    """复制旧 collection 的原始向量并校验数量，成功后移除旧 collection，返回迁移片段数。"""
    persist_directory = Path(Config.CHROMA_DIR)
    if not persist_directory.exists():
        print(f"[跳过] 未找到 Chroma 持久化目录：{persist_directory}")
        return 0
    client = chromadb.PersistentClient(path=str(persist_directory))
    try:
        legacy = client.get_collection(LEGACY_COLLECTION)
    except Exception:
        print(f"[跳过] 未找到旧 collection：{LEGACY_COLLECTION}")
        return 0

    payload = legacy.get(include=["embeddings", "documents", "metadatas"])
    ids = payload.get("ids") or []
    if not ids:
        print("[跳过] 旧 collection 为空")
        return 0
    embeddings = payload["embeddings"]
    if hasattr(embeddings, "tolist"):
        embeddings = embeddings.tolist()
    metadatas = [
        {**(metadata or {}), "knowledge_base_id": 1}
        for metadata in payload.get("metadatas", [])
    ]
    target = client.get_or_create_collection(
        DEFAULT_COLLECTION, metadata={"hnsw:space": "cosine"}
    )
    target.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=payload.get("documents") or [],
        metadatas=metadatas,
    )
    target_count = target.count()
    if target_count < len(ids):
        raise RuntimeError(f"向量迁移校验失败：旧集合 {len(ids)} 条，新集合 {target_count} 条")
    client.delete_collection(LEGACY_COLLECTION)
    print(f"[完成] 已迁移 {len(ids)} 个向量片段：{LEGACY_COLLECTION} -> {DEFAULT_COLLECTION}")
    return len(ids)


if __name__ == "__main__":
    migrate_legacy_vectors()

