from decimal import ROUND_HALF_UP, Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from dao import departments_dao
from dao.employees_dao import period
from database import get_db
from schema.departments_request import DeptCreate, DeptUpdate

depart_router = APIRouter()

HUNDRED = Decimal("100")


def cents_to_yuan(cents) -> float:
    return float((Decimal(cents or 0) / HUNDRED).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP))

def check_name(name: str) -> str:
    name = (name or "").strip()
    if not name or len(name) > 20:
        raise HTTPException(status_code=422, detail="名称为空或超长")
    return name


@depart_router.get("")
def list_departments(page: int = 1,
                     page_size: int = 20,
                     month: Optional[str] = Query(None, description="月份 yyyy-MM；不传查当前有效部门"),
                     include_history: bool = Query(False, description="是否包含历史版本与已删除数据（不传月份时有效）"),
                     db: Session = Depends(get_db)):
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")

    month = period.check_month(month) if month is not None else None
    if month:
        include_history = False

    items, total = departments_dao.get_departments(db, page, page_size, month, include_history)
    return {"code": 200,
            "message": "操作成功",
            "data": {"items": items, "total": total,
                     "month": month, "page": page, "page_size": page_size}
            }


@depart_router.post("")
def create_department(data: DeptCreate, db: Session = Depends(get_db)):
    name = check_name(data.name)

    if departments_dao.get_department_by_name(db, name):
        raise HTTPException(status_code=409, detail="名称已存在")

    dept = departments_dao.create_department(db, name)
    return {"code": 200,
            "message": "操作成功",
            "data": {"id": dept.dept_id, "name": dept.dept_name,
                     "create_time": dept.create_time.isoformat() if dept.create_time else None}
            }


@depart_router.get("/{department_id}")
def get_department(department_id: int,
                   month: Optional[str] = Query(None, description="月份 yyyy-MM，默认当月"),
                   db: Session = Depends(get_db)):
    month = period.resolve_month(month)

    dept = departments_dao.get_department(db, department_id, month)
    if dept is None:
        raise HTTPException(status_code=404, detail="部门不存在或该月份无效")

    return {"code": 200,
            "message": "操作成功",
            "data": {"id": dept.dept_id,
                     "name": dept.dept_name,
                     "del_flag": dept.del_flag,
                     "month": month,
                     "create_time": dept.create_time.isoformat() if dept.create_time else None,
                     "delete_time": dept.delete_time.isoformat() if dept.delete_time else None,
                     "headcount": departments_dao.count_active_employees(db, department_id, month),
                     "salary_total": cents_to_yuan(departments_dao.sum_salary_cents(db, department_id, month)),
                     "anomaly_employees": departments_dao.count_anomaly_employees(db, department_id, month),
                     }
            }


@depart_router.patch("/{department_id}")
def rename_department(department_id: int,data: DeptUpdate,db: Session = Depends(get_db)):
    """软更新部门名称：旧名称存档为历史版本，dept_id 保持不变。"""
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
    """软删除部门：del_flag='Y' + delete_time，不物理删除，历史数据保留。"""
    dept = departments_dao.delete_department(db, department_id)
    if dept is None:
        raise HTTPException(status_code=404, detail="部门不存在")

    return {"code": 200,
            "message": "删除成功",
            "data": {"deleted": True,
                     "id": dept.dept_id,
                     "del_flag": dept.del_flag,
                     "delete_time": dept.delete_time.isoformat() if dept.delete_time else None,
                     }
            }
