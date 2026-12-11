"""统一日志配置。

日志文件（默认放在项目根目录的 logs/ 下，目录不存在会自动创建）：

- logs/app.log   全部 INFO 及以上日志：接口访问、业务操作、启动信息；
                 按天切割，保留最近 30 天。
- logs/error.log 只记录 ERROR 及以上日志，含完整异常堆栈；
                 按天切割，保留最近 90 天。

使用方式：
    from logger import get_logger
    logger = get_logger(__name__)
    logger.info("...")
    logger.exception("保存失败")      # ERROR + 自动带上异常堆栈
"""

import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

# 日志目录固定在项目根目录（本文件所在目录），避免随启动目录变化
LOG_DIR = Path(__file__).resolve().parent / "logs"
APP_LOG_FILE = LOG_DIR / "app.log"
ERROR_LOG_FILE = LOG_DIR / "error.log"

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s:%(lineno)d | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def _file_handler(filename: Path, level: int, backup_count: int) -> TimedRotatingFileHandler:
    """按天切割的文件处理器，UTC+8 本地时间零点滚动。"""
    handler = TimedRotatingFileHandler(
        filename=str(filename),
        when="midnight",
        interval=1,
        backupCount=backup_count,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
    return handler


def setup_logging(level: int = logging.INFO) -> None:
    """初始化根日志器，重复调用只生效一次（uvicorn reload 会多次导入模块）。"""
    global _configured
    if _configured:
        return

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # 控制台输出
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(logging.Formatter(LOG_FORMAT, DATE_FORMAT))
    root.addHandler(console)

    # 全量日志文件
    root.addHandler(_file_handler(APP_LOG_FILE, level, backup_count=30))
    # 错误日志文件（ERROR/CRITICAL，带堆栈）
    root.addHandler(_file_handler(ERROR_LOG_FILE, logging.ERROR, backup_count=90))

    # 降低第三方库噪音
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("pymysql").setLevel(logging.WARNING)
    logging.getLogger("multipart").setLevel(logging.WARNING)

    _configured = True
    root.info("日志系统初始化完成：目录=%s", LOG_DIR)


def get_logger(name: str) -> logging.Logger:
    """获取业务日志器；首次调用会自动完成日志初始化。"""
    setup_logging()
    return logging.getLogger(name)
