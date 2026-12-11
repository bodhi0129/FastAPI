import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import declarative_base, sessionmaker

from logger import get_logger

logger = get_logger(__name__)

# 从 .env 文件读取数据库配置到环境变量
load_dotenv()

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")

# charset=utf8mb4：保证中文姓名、部门名、角色名不乱码
DATABASE_URL = (
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    f"?charset=utf8mb4"
)

# 创建数据库引擎
engine = create_engine(
    DATABASE_URL,
    pool_size=10,
    pool_pre_ping=True,   # 取连接前先 ping，避免空闲断连后报 Lost connection
    pool_recycle=3600,
    echo=False,
)

# 创建基类
Base = declarative_base()

# 创建会话工厂
Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

logger.info("数据库引擎初始化完成：host=%s port=%s db=%s user=%s", DB_HOST, DB_PORT, DB_NAME, DB_USER)


def check_db() -> bool:
    """服务启动时做一次连通性检查，失败时把原因写入日志。"""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        logger.exception("数据库连接失败：host=%s port=%s db=%s", DB_HOST, DB_PORT, DB_NAME)
        return False


def get_db():
    """FastAPI 依赖：每个请求一个 Session，请求结束自动关闭。

    业务主动抛出的 HTTPException（4xx/5xx）与未捕获异常都由 main.py
    的统一异常处理记录日志，这里只负责回滚未提交的事务。
    """
    db = Session()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
