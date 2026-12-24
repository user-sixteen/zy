"""统一 API 响应格式，让前端只需处理一种数据结构。"""

from __future__ import annotations

from typing import Any

from flask import jsonify


def success(data: Any = None, message: str = "操作成功", status: int = 200):
    """返回成功响应：业务码固定为 0，具体内容放在 data 中。"""
    return jsonify({"code": 0, "message": message, "data": data}), status


def failure(message: str, status: int = 400, code: int | None = None, data: Any = None):
    """返回失败响应：同时设置 HTTP 状态码与业务错误码。"""
    return jsonify({"code": code or status, "message": message, "data": data}), status

