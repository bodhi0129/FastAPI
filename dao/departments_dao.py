from datetime import date, datetime, time
from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from model.attendance_records_model import AttendanceRecords
from model.departments_model import Departments
from model.employees_model import Employees
from model.salaries_model import Salaries


def get_departments(db: Session, page: int = 1, page_size: int = 20):
    headcount = func.count(Employees.emp_id).label("headcount")

    query = (db.query(Departments.dept_id.label("id"),
                      Departments.dept_name.label("name"),
                      Departments.create_time.label("create_time"),
                      headcount
                      )
             .outerjoin(Employees, (Employees.dept_id == Departments.dept_id) & (Employees.del_flag == "Y"))
             .filter(Departments.delete_time.is_(None))
             .group_by(Departments.dept_id, Departments.dept_name, Departments.create_time)
             .order_by(Departments.dept_id)
             )

    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()

    items = [{"id": r.id, 
              "name": r.name,
              "headcount": r.headcount,
              "create_time": r.create_time.isoformat() if r.create_time else None
              } for r in rows
             ]
    return items, total


def get_department(db: Session, dept_id: int):
    return (db.query(Departments)
              .filter(Departments.dept_id == dept_id, Departments.delete_time.is_(None))
              .first())


def get_department_by_name(db: Session, dept_name: str, exclude_id=None):
    query = (db.query(Departments)
             .filter(Departments.dept_name == dept_name,Departments.delete_time.is_(None))
             )
    if exclude_id is not None:
        query = query.filter(Departments.dept_id != exclude_id)
    return query.first()


def count_active_employees(db: Session, dept_id: int) -> int:
    return int(db.query(func.count(Employees.emp_id))
               .filter(Employees.dept_id == dept_id, Employees.del_flag == "Y")
               .scalar() or 0)


def sum_salary_cents(db: Session, dept_id: int, month: str) -> int:
    return int(db.query(func.coalesce(func.sum(Salaries.amount), 0))
               .filter(Salaries.dept_id == dept_id, Salaries.sal_month == month)
               .scalar() or 0)


def month_range(month: str):
    year, mon = int(month[:4]), int(month[5:7])
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start, end


def count_anomaly_employees(db: Session, dept_id: int, month: str) -> int:
    start, end = month_range(month)
    count = (db.query(func.count(func.distinct(AttendanceRecords.emp_code)))
               .filter(AttendanceRecords.dept_id == dept_id,
                       AttendanceRecords.record_statu.in_(("迟到", "缺勤")),
                       AttendanceRecords.record_date >= start,
                       AttendanceRecords.record_date < end
                       )
               .scalar()
             )
    return int(count or 0)


def create_department(db: Session, dept_name: str):
    dept = Departments(dept_name=dept_name, create_time=datetime.now())
    try:
        db.add(dept)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(dept)
    return dept


def update_department_name(db: Session, dept_id: int, dept_name: str):
    dept = get_department(db, dept_id)
    if dept is None:
        return None

    # 数据库已去掉唯一约束，改名前在未删除范围内查重（排除自己）
    if get_department_by_name(db, dept_name, exclude_id=dept_id):
        raise HTTPException(status_code=409, detail="名称与现有部门重复")

    dept.dept_name = dept_name
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(dept)
    return dept


def delete_department(db: Session, dept_id: int):
    dept = get_department(db, dept_id)
    if dept is None:
        return None

    if count_active_employees(db, dept_id) > 0:
        raise HTTPException(status_code=409, detail="该部门仍有在职成员，无法删除")

    try:
        dept.delete_time = datetime.now()
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(dept)
    return dept
