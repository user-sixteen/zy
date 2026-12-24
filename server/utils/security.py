"""认证与权限工具：MD5 密码摘要、JWT 签发解析及角色装饰器。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import wraps
import hashlib
import hmac

from flask import current_app, g, request
import jwt

from extensions import db
from models import User
from utils.errors import ApiError


def md5_password(raw_password: str) -> str:
    """按教学项目要求计算 32 位小写 MD5 摘要（生产环境应改用 bcrypt/Argon2）。"""
    return hashlib.md5(raw_password.encode("utf-8")).hexdigest()


def verify_password(raw_password: str, stored_hash: str) -> bool:
    """使用恒定时间比较密码摘要，降低时序侧信道风险。"""
    return hmac.compare_digest(md5_password(raw_password), stored_hash.lower())


def create_access_token(user: User) -> str:
    """为指定用户签发带过期时间、用户编号与角色的 HS256 JWT。"""
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=current_app.config["JWT_EXPIRE_HOURS"])
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": now,
        "exp": expires,
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def get_bearer_token() -> str | None:
    """从 Authorization: Bearer <token> 请求头中提取令牌。"""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    return header[7:].strip() or None


def login_required(view):
    """校验 JWT 并加载当前有效用户，将结果放入 g.current_user。"""

    @wraps(view)
    def wrapped(*args, **kwargs):
        """在进入业务视图前完成身份认证。"""
        token = get_bearer_token()
        if token is None:
            raise ApiError("请先登录后再继续操作", 401)
        try:
            payload = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
            user_id = int(payload.get("sub", "0"))
        except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, TypeError, ValueError):
            raise ApiError("登录状态已失效，请重新登录", 401) from None

        user = db.session.get(User, user_id)
        if user is None or not user.is_active:
            raise ApiError("账号不存在或已被停用", 401)
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """在登录校验基础上限制只有管理员角色可以访问。"""

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        """确认当前用户具备管理员角色。"""
        if g.current_user.role != "admin":
            raise ApiError("该功能仅限管理员使用", 403)
        return view(*args, **kwargs)

    return wrapped

