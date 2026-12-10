from datetime import datetime
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from model.departments_model import Departments
from model.employees_model import Employees
from model.roles_model import Roles
from model.salaries_model import Salaries

def employee_to_dict(emp: Employees, dept_name=None, role_name=None) -> dict:
    return {"id": emp.emp_id,
            "employee_no": emp.emp_code,
            "name": emp.emp_name,
            "position": emp.job,
            "department_id": emp.dept_id,
            "department_name": dept_name,
            "role_id": emp.role_id,
            "role_name": role_name,
            "emp_status": emp.del_flag,
            "create_time": emp.create_time.isoformat() if emp.create_time else None,
            "delete_time": emp.delete_time.isoformat() if emp.delete_time else None,
            }


def query_employees(db: Session,
                    employee_no=None,
                    name=None,
                    department_id=None,
                    emp_status: str = "Y",
                    page: int = 1,
                    page_size: int = 20):
    query = (db.query(Employees, Departments.dept_name, Roles.role_name)
             .outerjoin(Departments, Departments.dept_id == Employees.dept_id)
             .outerjoin(Roles, Roles.role_id == Employees.role_id)
             .filter(Employees.del_flag == emp_status)
             )

    if employee_no:
        query = query.filter(Employees.emp_code == employee_no)
    if name:
        query = query.filter(Employees.emp_name.like(f"%{name}%"))
    if department_id is not None:
        query = query.filter(Employees.dept_id == department_id)

    total = query.count()
    rows = (query.order_by(Employees.emp_id)
            .offset((page - 1) * page_size)
            .limit(page_size).all()
            )

    items = [employee_to_dict(emp, dept_name, role_name) for emp, dept_name, role_name in rows]
    return items, total


def get_employee(db: Session, emp_id: int):
    return db.query(Employees).filter(Employees.emp_id == emp_id).first()


def get_by_no(db: Session, employee_no: str):
    return db.query(Employees).filter(Employees.emp_code == employee_no).first()


def get_department(db: Session, dept_id: int):
    return (db.query(Departments)
            .filter(Departments.dept_id == dept_id, Departments.delete_time.is_(None))
            .first()
            )


def get_role(db: Session, role_id: int):
    return db.query(Roles).filter(Roles.role_id == role_id).first()


def department_name(db: Session, dept_id):
    dept = get_department(db, dept_id) if dept_id is not None else None
    return dept.dept_name if dept else None


def role_name(db: Session, role_id):
    role = get_role(db, role_id) if role_id is not None else None
    return role.role_name if role else None


def last_salary_month(db: Session, emp_code: str):
    return db.query(func.max(Salaries.sal_month)).filter(Salaries.emp_code == emp_code).scalar()


def create_employee(db: Session,
                    employee_no: str,
                    name: str,
                    position: str,
                    department_id: int,
                    role_id: int,
                    emp_status: str = "Y"):
    now = datetime.now()
    emp = Employees(emp_code=employee_no,
                    emp_name=name,
                    job=position or "",
                    dept_id=department_id,
                    role_id=role_id,
                    del_flag=emp_status,
                    create_time=now,
                    delete_time=now if emp_status == "N" else None)
    try:
        db.add(emp)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="工号已存在")
    except Exception:
        db.rollback()
        raise
    db.refresh(emp)
    return emp


def set_status(db: Session, emp: Employees, emp_status: str):
    """设置在职状态：Y 在职、N 离职。

    离职时写入 delete_time（已是离职且已有时间时保留原值，重复操作幂等）；
    恢复在职时清空 delete_time，保证月度报表能按在职周期还原人数。
    """
    if emp_status == "N":
        if emp.del_flag != "N" or emp.delete_time is None:
            emp.delete_time = datetime.now()
        emp.del_flag = "N"
    else:
        emp.del_flag = "Y"
        emp.delete_time = None
    return save(db, emp)


def save(db: Session, emp: Employees):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="工号已存在")
    except Exception:
        db.rollback()
        raise
    db.refresh(emp)
    return emp
