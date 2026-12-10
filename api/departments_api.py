import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from dao import departments_dao
from database import get_db
from schema.departments_request import DeptCreate, DeptUpdate

depart_router = APIRouter()

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
HUNDRED = Decimal("100")


def cents_to_yuan(cents) -> float:
    return float((Decimal(cents or 0) / HUNDRED).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP))

def check_name(name: str) -> str:
    name = (name or "").strip()
    if not name or len(name) > 20:
        raise HTTPException(status_code=422, detail="名称为空或超长")
    return name


def check_month(month: str) -> None:
    if not MONTH_RE.match(month):
        raise HTTPException(status_code=422, detail="月份格式错误，应为 yyyy-MM")


@depart_router.get("")
def list_departments(page: int = 1, page_size: int = 20, db: Session = Depends(get_db)):
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")

    items, total = departments_dao.get_departments(db, page, page_size)
    return {"code": 200,
            "message": "操作成功",
            "data": {"items": items, "total": total, "page": page, "page_size": page_size}
            }


@depart_router.post("")
def create_department(data: DeptCreate, db: Session = Depends(get_db)):
    name = check_name(data.name)

    if departments_dao.get_department_by_name(db, name):
        raise HTTPException(status_code=409, detail="名称已存在")

    dept = departments_dao.create_department(db, name)
    return {"code": 200,
            "message": "操作成功",
            "data": {"id": dept.dept_id, "name": dept.dept_name}
            }


@depart_router.get("/{department_id}")
def get_department(department_id: int, month: str = None, db: Session = Depends(get_db)):
    dept = departments_dao.get_department(db, department_id)
    if dept is None:
        raise HTTPException(status_code=404, detail="部门不存在")

    if month is None:
        month = date.today().strftime("%Y-%m")
    check_month(month)

    return {"code": 200,
            "message": "操作成功",
            "data": {"id": dept.dept_id,
                     "name": dept.dept_name,
                     "create_time": dept.create_time.isoformat() if dept.create_time else None,
                     "headcount": departments_dao.count_active_employees(db, department_id),
                     "salary_total": cents_to_yuan(departments_dao.sum_salary_cents(db, department_id, month)),
                     "anomaly_employees": departments_dao.count_anomaly_employees(db, department_id, month),
                     "month": month,
                     }
            }


@depart_router.patch("/{department_id}")
def rename_department(department_id: int,data: DeptUpdate,db: Session = Depends(get_db)):
    name = check_name(data.name)

    dept = departments_dao.update_department_name(db, department_id, name)
    if dept is None:
        raise HTTPException(status_code=404, detail="部门不存在")

    return {"code": 200,
            "message": "操作成功",
            "data": {"id": dept.dept_id, "name": dept.dept_name}
            }


@depart_router.delete("/{department_id}")
def delete_department(department_id: int, db: Session = Depends(get_db)):
    dept = departments_dao.delete_department(db, department_id)
    if dept is None:
        raise HTTPException(status_code=404, detail="部门不存在")

    return {"code": 200,
            "message": "删除成功",
            "data": {"deleted": True}
            }
