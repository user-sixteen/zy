"""Flask 应用工厂与本地开发入口。"""

from __future__ import annotations

from pathlib import Path
import logging
import os

from flask import Flask, jsonify, send_from_directory
from werkzeug.exceptions import NotFound

from config import Config
from extensions import cors, db
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.chat import chat_bp
from routes.documents import documents_bp
from routes.knowledge_bases import knowledge_bases_bp
from utils.errors import register_error_handlers


FRONTEND_DIST = Path(__file__).resolve().parent.parent / "client" / "dist"


def create_app(config_object=None) -> Flask:
    """创建并配置 Flask 应用，注册扩展、蓝图、异常处理器和静态前端。"""
    has_frontend = FRONTEND_DIST.exists()
    # 关闭 Flask 默认静态路由，构建后由下方显式路由同时处理静态资源与 SPA 回退。
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if config_object is not None:
        if isinstance(config_object, dict):
            app.config.update(config_object)
        else:
            app.config.from_object(config_object)

    app.json.ensure_ascii = False
    app.json.sort_keys = False
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")

    db.init_app(app)
    cors.init_app(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=False,
    )

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(documents_bp)
    app.register_blueprint(knowledge_bases_bp)
    app.register_blueprint(chat_bp)
    register_error_handlers(app)

    @app.get("/api/health")
    def health():
        """返回轻量健康检查与当前配置的模型名，不主动调用外部模型。"""
        return jsonify(
            {
                "code": 0,
                "message": "服务运行中",
                "data": {
                    "service": "enterprise-qa-server",
                    "llm_model": app.config["LLM_MODEL"],
                    "embedding_model": app.config["EMBEDDING_MODEL"],
                    "vector_store": "Chroma",
                },
            }
        )

    @app.after_request
    def add_security_headers(response):
        """为每个响应补充基础安全头，降低 MIME 嗅探与点击劫持风险。"""
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # 若已执行前端构建，可由 Flask 单进程同时托管页面与 API，便于部署演示。
    if has_frontend:
        @app.get("/")
        def serve_index():
            """返回构建后的前端入口页面。"""
            return send_from_directory(FRONTEND_DIST, "index.html")

        @app.get("/<path:asset_path>")
        def serve_frontend(asset_path: str):
            """返回真实静态文件；对 Vue Router 的页面路径回退到 index.html。"""
            if asset_path.startswith("api/"):
                raise NotFound()
            candidate = (FRONTEND_DIST / asset_path).resolve()
            if FRONTEND_DIST.resolve() in candidate.parents and candidate.is_file():
                return send_from_directory(FRONTEND_DIST, asset_path)
            # 带扩展名却找不到的文件按真实 404 处理，避免把缺失脚本误当成 HTML。
            if Path(asset_path).suffix:
                raise NotFound()
            return send_from_directory(FRONTEND_DIST, "index.html")

    return app


app = create_app()


if __name__ == "__main__":
    # debug 仅用于本地学习；部署时请通过环境变量关闭，并使用 gunicorn/waitress。
    debug_enabled = os.getenv("FLASK_ENV", "development") == "development"
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=debug_enabled)

