from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from dao import employees_dao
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


VALID_EMP_STATUS = ("Y", "N")


def check_emp_status(status) -> str:
    """在职状态只允许 Y 在职、N 离职；小写会自动转大写。"""
    status = (status or "").strip().upper()
    if status not in VALID_EMP_STATUS:
        raise HTTPException(status_code=422, detail="在职状态只能是 Y（在职）/ N（离职）")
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
                   emp_status: Optional[str] = None,
                   page: int = 1,
                   page_size: int = 20,
                   db: Session = Depends(get_db)):
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")

    # 默认只查在职（Y）；传 N 查离职，其他值 422
    emp_status = "Y" if emp_status is None else check_emp_status(emp_status)

    items, total = employees_dao.query_employees(db,
                                                 employee_no=employee_no,
                                                 name=name,
                                                 department_id=department_id,
                                                 emp_status=emp_status,
                                                 page=page,
                                                 page_size=page_size
                                                 )

    return {"code": 200, 
            "message": "操作成功",
            "data": {"items": items, "total": total,"page": page, "page_size": page_size}
            }


@employees_router.post("")
def create_employee(data: EmployeeCreate, db: Session = Depends(get_db)):
    employee_no = check_text(data.employee_no, "工号", 20)
    name = check_text(data.name, "姓名", 50)
    position = check_text(data.position, "岗位", 50, required=False)

    if employees_dao.get_department(db, data.department_id) is None:
        raise HTTPException(status_code=422, detail="部门不存在")
    if employees_dao.get_role(db, data.role_id) is None:
        raise HTTPException(status_code=422, detail="角色不存在")
    if employees_dao.get_by_no(db, employee_no):
        raise HTTPException(status_code=409, detail="工号已存在")

    emp_status = check_emp_status(data.emp_status if data.emp_status is not None else "Y")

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
def get_employee(emp_id: int, db: Session = Depends(get_db)):
    emp = employees_dao.get_employee(db, emp_id)
    if emp is None:
        raise HTTPException(status_code=404, detail="员工不存在")

    data = profile(db, emp)
    data["last_salary_month"] = employees_dao.last_salary_month(db, emp.emp_code)
    return {"code": 200,
            "message": "操作成功",
            "data": data}


@employees_router.patch("/{emp_id}")
def update_employee(emp_id: int, data: EmployeeUpdate, db: Session = Depends(get_db)):
    fields = data.model_dump(exclude_unset=True)
    if not fields:
        raise HTTPException(status_code=422, detail="请求体不能为空")

    emp = employees_dao.get_employee(db, emp_id)
    if emp is None:
        raise HTTPException(status_code=404, detail="员工不存在")

    if "name" in fields:
        emp.emp_name = check_text(fields["name"], "姓名", 50)
    if "position" in fields:
        emp.job = check_text(fields["position"], "岗位", 50, required=False)
    if "department_id" in fields:
        if employees_dao.get_department(db, fields["department_id"]) is None:
            raise HTTPException(status_code=422, detail="部门不存在")
        emp.dept_id = fields["department_id"]
    if "role_id" in fields:
        if employees_dao.get_role(db, fields["role_id"]) is None:
            raise HTTPException(status_code=422, detail="角色不存在")
        emp.role_id = fields["role_id"]
    if "emp_status" in fields:
        emp = employees_dao.set_status(db, emp, check_emp_status(fields["emp_status"]))
    else:
        emp = employees_dao.save(db, emp)

    return {"code": 200,
            "message": "操作成功",
            "data": profile(db, emp)
            }


@employees_router.delete("/{emp_id}")
def delete_employee(emp_id: int, db: Session = Depends(get_db)):
    emp = employees_dao.get_employee(db, emp_id)
    if emp is None:
        raise HTTPException(status_code=404, detail="员工不存在")

    # 已离职（N）时保持幂等，不覆盖首次离职时间
    emp = employees_dao.set_status(db, emp, "N")

    return {"code": 200,
            "message": "离职成功",
            "data": {"emp_status": emp.del_flag,
                     "delete_time": emp.delete_time.isoformat() if emp.delete_time else None,
                     "id": emp.emp_id
                     }
            }
