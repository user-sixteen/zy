"""Flask 扩展实例：单独定义，避免路由与模型之间循环导入。"""

from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy


db = SQLAlchemy()
cors = CORS()

