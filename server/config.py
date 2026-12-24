"""应用配置：集中管理 Flask、MySQL、Ollama、Chroma 与上传限制。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(value: str | bool | None, default: bool = False) -> bool:
    """把环境变量中的布尔值文本转换为 Python 布尔值。"""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """默认运行配置，所有可变项都可以通过 server/.env 覆盖。"""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me-enterprise-qa-2026")
    JWT_EXPIRE_HOURS = int(os.getenv("JWT_EXPIRE_HOURS", "24"))

    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://qa_app:qa_password@127.0.0.1:3306/db_enterprise_qa?charset=utf8mb4",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}

    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:8b")
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "qwen3-embedding:4b")

    CHROMA_DIR = os.getenv("CHROMA_DIR", str(BASE_DIR / "storage" / "chroma"))
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    MARKDOWN_FOLDER = os.getenv("MARKDOWN_FOLDER", str(BASE_DIR / "storage" / "markdown"))
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "10"))
    MAX_CONTENT_LENGTH = (MAX_UPLOAD_MB + 1) * 1024 * 1024

    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "700"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))
    RETRIEVE_TOP_K = int(os.getenv("RETRIEVE_TOP_K", "4"))
    MIN_RELEVANCE = float(os.getenv("MIN_RELEVANCE", "0.2"))
    LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.2"))
    LLM_THINKING = _as_bool(os.getenv("LLM_THINKING"), False)

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]


class TestingConfig(Config):
    """自动化测试配置：使用内存数据库并关闭跨域限制。"""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SECRET_KEY = "test-secret-key"
    CORS_ORIGINS = ["*"]
    OLLAMA_BASE_URL = "http://ollama.test"

