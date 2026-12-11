import time
from contextlib import asynccontextmanager

import uvicorn
from fastapi import APIRouter, FastAPI, Request
from fastapi.exception_handlers import (
    http_exception_handler as default_http_exception_handler,
    request_validation_exception_handler as default_request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.attendance_records_api import attend_router
from api.departments_api import depart_router
from api.employees_api import employees_router
from api.reports_api import reports_router
from api.roles_api import roles_router
from api.salaries_api import salaries_router
from database import check_db
from logger import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时检查数据库，停止时记录日志。"""
    logger.info("=" * 70)
    logger.info("FastAPI 服务启动 | version=%s | docs=/docs", app.version)
    if check_db():
        logger.info("数据库连接检测通过")
    else:
        logger.error("数据库连接检测失败，请检查 .env 中的数据库配置")
    yield
    logger.info("FastAPI 服务停止")
    logger.info("=" * 70)


app = FastAPI(version="1.0.0", lifespan=lifespan)

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(employees_router, prefix="/employees",tags=["员工管理"])
api_router.include_router(roles_router, prefix="/roles",tags=["角色管理"])
api_router.include_router(depart_router, prefix="/departments",tags=["部门管理"])
api_router.include_router(salaries_router, prefix="/salaries",tags=["薪资管理"])
api_router.include_router(attend_router, prefix="/attendance-records",tags=["考勤管理"])
api_router.include_router(reports_router, prefix="/reports",tags=["报表与看板"])

app.include_router(api_router)


def _request_line(request: Request) -> str:
    """拼出用于日志的请求行：方法 + 路径（带查询串）。"""
    path = request.url.path
    if request.url.query:
        path = f"{path}?{request.url.query}"
    return f"{request.method} {path}"


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录每个请求的状态码与耗时；4xx 记为 WARNING，5xx 记为 ERROR。"""
    started = time.perf_counter()
    response = await call_next(request)
    cost_ms = (time.perf_counter() - started) * 1000

    client = request.client.host if request.client else "-"
    message = "接口返回 %s | %s | client=%s | %.1fms"
    args = (response.status_code, _request_line(request), client, cost_ms)
    if response.status_code >= 500:
        logger.error(message, *args)
    elif response.status_code >= 400:
        logger.warning(message, *args)
    else:
        logger.info(message, *args)
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """业务主动抛出的 HTTPException：4xx 记 WARNING，5xx 记 ERROR。"""
    if exc.status_code >= 500:
        logger.error("业务异常 %s | %s | detail=%s", exc.status_code, _request_line(request), exc.detail)
    else:
        logger.warning("请求被拒绝 %s | %s | detail=%s", exc.status_code, _request_line(request), exc.detail)
    return await default_http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """请求参数校验失败（FastAPI 422）：记录字段级原因，响应格式保持不变。"""
    logger.warning("参数校验失败 | %s | %s", _request_line(request), exc.errors())
    return await default_request_validation_exception_handler(request, exc)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """兜底异常：把完整堆栈写入 logs/error.log，对外只返回通用提示。"""
    # 显式传 exc_info=exc，确保即使当前不在 except 上下文中也能记录堆栈
    logger.error("未捕获异常 | %s | %s: %s", _request_line(request), type(exc).__name__, exc,
                 exc_info=exc)
    return JSONResponse(status_code=500,
                        content={"detail": "服务器内部错误，请查看 logs/error.log"})


if __name__ == "__main__":
    # log_config=None：沿用本项目的日志配置，让 uvicorn 的启动/访问日志也进入 logs/app.log
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True, log_config=None)
