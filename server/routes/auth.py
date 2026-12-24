"""认证接口：登录、获取当前用户与退出登录。"""

from __future__ import annotations

from flask import Blueprint, current_app, g, request

from extensions import db
from models import User, utcnow
from utils.errors import ApiError
from utils.responses import success
from utils.security import create_access_token, login_required, verify_password


auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.post("/login")
def login():
    """校验账号和 MD5 密码摘要，成功后返回 JWT 与用户公开信息。"""
    payload = request.get_json(silent=True) or {}
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    if not username or not password:
        raise ApiError("请输入用户名和密码", 400)
    if len(username) > 50 or len(password) > 128:
        raise ApiError("用户名或密码格式不正确", 400)

    user = User.query.filter_by(username=username).first()
    # 用户不存在与密码错误使用同一提示，避免泄露账号是否存在。
    if user is None or not verify_password(password, user.password_hash):
        raise ApiError("用户名或密码错误", 401)
    if not user.is_active:
        raise ApiError("账号已停用，请联系管理员", 403)

    user.last_login_at = utcnow()
    db.session.commit()
    token = create_access_token(user)
    return success(
        {
            "token": token,
            "token_type": "Bearer",
            "expires_in": current_app.config["JWT_EXPIRE_HOURS"] * 60 * 60,
            "user": user.to_dict(),
        },
        "登录成功",
    )


@auth_bp.get("/me")
@login_required
def current_user():
    """返回当前有效登录用户的信息，供前端刷新页面后恢复会话。"""
    return success(g.current_user.to_dict())


@auth_bp.post("/logout")
@login_required
def logout():
    """退出登录；JWT 无状态，客户端收到响应后需自行清除令牌。"""
    return success(None, "已安全退出")

