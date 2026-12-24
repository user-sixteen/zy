"""业务异常与全局异常处理。"""

from __future__ import annotations

import logging

from flask import Flask
from werkzeug.exceptions import HTTPException

from extensions import db
from utils.responses import failure


logger = logging.getLogger(__name__)


class ApiError(Exception):
    """可预期的业务异常，由全局处理器转换为统一 JSON 响应。"""

    def __init__(self, message: str, status: int = 400, code: int | None = None, data=None):
        """保存错误提示、HTTP 状态码和可选附加数据。"""
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code or status
        self.data = data


def register_error_handlers(app: Flask) -> None:
    """为应用注册统一的业务、HTTP 与兜底异常处理器。"""

    @app.errorhandler(ApiError)
    def handle_api_error(error: ApiError):
        """把 ApiError 转成统一格式的 JSON。"""
        return failure(error.message, error.status, error.code, error.data)

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        """把 404、405、413 等 Werkzeug 异常转为中文提示。"""
        messages = {
            400: "请求格式不正确",
            401: "请先登录后再继续操作",
            403: "当前账号无权执行此操作",
            404: "请求的资源不存在",
            405: "请求方法不被允许",
            413: "上传文件过大，请检查文件大小",
        }
        return failure(messages.get(error.code, error.description or "请求失败"), error.code or 500)

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        """记录未预期异常并回滚数据库，避免把堆栈暴露给前端。"""
        db.session.rollback()
        logger.exception("服务器内部异常：%s", error)
        return failure("服务器开小差了，请稍后再试", 500)

