from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from dao import departments_dao, employees_dao, roles_dao, salaries_dao
from dao.employees_dao import period
from database import get_db
from schema.employees_request import EmployeeCreate, EmployeeUpdate

employees_router = APIRouter()


def check_text(value, field: str, max_len: int = 50, required: bool = True) -> str:
    value = (value or "").strip()
    if required and not value:
        raise HTTPException(status_code=422, detail=f"{field}不能为空")
    if len(value) > max_len:
        raise HTTPException(status_code=422, detail=f"{field}超长（上限 {max_len}）")
    return value


def check_emp_status(status) -> str:
    """是否在职只允许“在职”或“离职”。"""
    status = (status or "").strip()
    if status not in ("在职", "离职"):
        raise HTTPException(status_code=422, detail="是否在职只能是 在职 或 离职")
    return status


def profile(db: Session, emp) -> dict:
    return employees_dao.employee_to_dict(emp,
                                          employees_dao.department_name(db, emp.dept_id),
                                          employees_dao.role_name(db, emp.role_id)
                                          )


@employees_router.get("")
def list_employees(employee_no: Optional[str] = None,
                   name: Optional[str] = None,
                   department_id: Optional[int] = None,
                   role_id: Optional[int] = None,
                   month: Optional[str] = Query(None, description="月份 yyyy-MM；不传查当前数据"),
                   emp_status: Optional[str] = Query(None, description="在职 / 离职"),
                   include_history: bool = Query(False, description="是否包含历史版本与已删除数据（不传月份时有效）"),
                   page: int = 1,
                   page_size: int = 20,
                   db: Session = Depends(get_db)):
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")

    month = period.check_month(month) if month is not None else None

    # 前端固定传“在职”或“离职”，不传默认查在职
    if include_history:
        emp_status = None
    elif emp_status is None:
        emp_status = "在职"
    elif emp_status not in ("在职", "离职"):
        raise HTTPException(status_code=422, detail="emp_status 只能是 在职 或 离职")

    if month:
        include_history = False

    items, total = employees_dao.query_employees(db,
                                                 employee_no=employee_no,
                                                 name=name,
                                                 department_id=department_id,
                                                 role_id=role_id,
                                                 month=month,
                                                 emp_status=emp_status,
                                                 include_history=include_history,
                                                 page=page,
                                                 page_size=page_size
                                                 )

    return {"code": 200, 
            "message": "操作成功",
            "data": {"items": items, "total": total,
                     "month": month, "page": page, "page_size": page_size}
            }


@employees_router.post("")
def create_employee(data: EmployeeCreate, db: Session = Depends(get_db)):
    employee_no = check_text(data.employee_no, "工号", 20)
    name = check_text(data.name, "姓名", 50)
    position = check_text(data.position, "岗位", 50, required=False)

    if departments_dao.get_department(db, data.department_id) is None:
        raise HTTPException(status_code=422, detail="部门不存在")
    if roles_dao.get_role_by_id(db, data.role_id) is None:
        raise HTTPException(status_code=422, detail="角色不存在")
    if employees_dao.get_by_no(db, employee_no):
        raise HTTPException(status_code=409, detail="工号已存在")

    emp_status = check_emp_status(data.emp_status if data.emp_status is not None else "在职")

    emp = employees_dao.create_employee(db,
                                        employee_no,
                                        name,
                                        position,
                                        data.department_id,
                                        data.role_id,
                                        emp_status
                                        )
    return {"code": 200, 
            "message": "操作成功", 
            "data": profile(db, emp)
            }


@employees_router.get("/{emp_id}")
def get_employee(emp_id: int,
                 month: Optional[str] = Query(None, description="月份 yyyy-MM；传月份时校验该月是否在职"),
                 db: Session = Depends(get_db)):
    """按主键查员工详情，历史版本与已删除（离职）记录同样可以查看。"""
    emp = employees_dao.get_employee(db, emp_id)
    if emp is None:
        raise HTTPException(status_code=404, detail="员工不存在")

    if month is not None:
        month = period.check_month(month)
        if not period.employee_active(db, emp.emp_code, month):
            raise HTTPException(status_code=404, detail="该员工在该月份不在职")

    data = profile(db, emp)
    data["last_salary_month"] = salaries_dao.last_salary_month(db, emp.emp_code)
    data["month"] = month
    return {"code": 200,
            "message": "操作成功",
            "data": data}


@employees_router.get("/{emp_id}/history")
def list_employee_history(emp_id: int,
                          month: Optional[str] = Query(None, description="月份 yyyy-MM；传月份时校验该月是否在职"),
                          db: Session = Depends(get_db)):
    """某员工的全部历史版本（含当前、被更新替代的历史版本、已删除/离职）。"""
    emp = employees_dao.get_employee(db, emp_id)
    if emp is None:
        raise HTTPException(status_code=404, detail="员工不存在")

    if month is not None:
        month = period.check_month(month)
        if not period.employee_active(db, emp.emp_code, month):
            raise HTTPException(status_code=404, detail="该员工在该月份不在职")

    items = employees_dao.employee_history(db, emp.emp_code)
    return {"code": 200,
            "message": "操作成功",
            "data": {"employee_no": emp.emp_code, "month": month,
                     "items": items, "total": len(items)}
            }


@employees_router.patch("/{emp_id}")
def update_employee(emp_id: int, data: EmployeeUpdate, db: Session = Depends(get_db)):
    """软更新员工：业务字段变化时先存档旧版本，再更新当前行；状态变更直接改当前行。"""
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=422, detail="请求体不能为空")

    emp = employees_dao.get_editable_employee(db, emp_id)
    if emp is None:
        if employees_dao.get_employee(db, emp_id) is not None:
            raise HTTPException(status_code=409, detail="历史版本数据不允许修改")
        raise HTTPException(status_code=404, detail="员工不存在")
    if emp.delete_time is not None:
        raise HTTPException(status_code=409, detail="离职员工不允许编辑")

    changes = {}
    if "name" in fields:
        changes["emp_name"] = check_text(fields["name"], "姓名", 50)
    if "position" in fields:
        changes["job"] = check_text(fields["position"], "岗位", 50, required=False)
    if "department_id" in fields:
        if departments_dao.get_department(db, fields["department_id"]) is None:
            raise HTTPException(status_code=422, detail="部门不存在")
        changes["dept_id"] = fields["department_id"]
    if "role_id" in fields:
        if roles_dao.get_role_by_id(db, fields["role_id"]) is None:
            raise HTTPException(status_code=422, detail="角色不存在")
        changes["role_id"] = fields["role_id"]

    emp_status = check_emp_status(fields["emp_status"]) if "emp_status" in fields else None

    emp = employees_dao.update_employee(db, emp, changes, emp_status)

    return {"code": 200,
            "message": "操作成功",
            "data": profile(db, emp)
            }


@employees_router.delete("/{emp_id}")
def delete_employee(emp_id: int, db: Session = Depends(get_db)):
    """软删除（离职）：del_flag='Y' + delete_time，不物理删除，历史数据保留。"""
    emp = employees_dao.get_editable_employee(db, emp_id)
    if emp is None:
        if employees_dao.get_employee(db, emp_id) is not None:
            raise HTTPException(status_code=409, detail="历史版本数据不允许删除")
        raise HTTPException(status_code=404, detail="员工不存在")
    if emp.delete_time is not None:
        raise HTTPException(status_code=409, detail="该员工已离职，不能重复操作")

    # 已离职（N）时保持幂等，不覆盖首次离职时间
    emp = employees_dao.set_status(db, emp, "离职")

    return {"code": 200,
            "message": "离职成功",
            "data": {"emp_status": emp.emp_status,
                     "del_flag": emp.del_flag,
                     "delete_time": emp.delete_time.isoformat() if emp.delete_time else None,
                     "id": emp.emp_id
                     }
            }
