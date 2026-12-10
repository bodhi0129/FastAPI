import uvicorn
from fastapi import APIRouter, FastAPI

from api.attendance_records_api import attend_router
from api.departments_api import depart_router
from api.employees_api import employees_router
from api.reports_api import reports_router
from api.roles_api import roles_router
from api.salaries_api import salaries_router

app = FastAPI(version="1.0.0")

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(employees_router, prefix="/employees",tags=["员工管理"])
api_router.include_router(roles_router, prefix="/roles",tags=["角色管理"])
api_router.include_router(depart_router, prefix="/departments",tags=["部门管理"])
api_router.include_router(salaries_router, prefix="/salaries",tags=["薪资管理"])
api_router.include_router(attend_router, prefix="/attendance-records",tags=["考勤管理"])
api_router.include_router(reports_router, prefix="/reports",tags=["报表与看板"])

app.include_router(api_router)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
