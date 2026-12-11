from datetime import datetime
from fastapi import HTTPException
from sqlalchemy import and_, func
from sqlalchemy.orm import Session
from dao.employees_dao import period, soft_delete
from logger import get_logger
from model.attendance_records_model import AttendanceRecords
from model.departments_model import Departments
from model.employees_model import Employees
from model.salaries_model import Salaries

logger = get_logger(__name__)


def get_departments(db: Session, page: int = 1, page_size: int = 20,
                    month: str = None, include_history: bool = False):
    """部门分页列表。

    - month 不传：当前有效部门，headcount 为当前在职人数；
      include_history=True 时连历史版本与已删除部门一起返回。
    - month 传：该月有效的部门，headcount 为该月在岗人数。
    """
    headcount = func.count(Employees.emp_id).label("headcount")

    if month:
        emp_cond = and_(Employees.dept_id == Departments.dept_id,
                        period.employee_active_in_month(month))
    else:
        emp_cond = and_(Employees.dept_id == Departments.dept_id,
                        period.employee_current())

    query = (db.query(Departments.dept_id.label("id"),
                      Departments.dept_name.label("name"),
                      Departments.del_flag.label("del_flag"),
                      Departments.create_time.label("create_time"),
                      Departments.delete_time.label("delete_time"),
                      headcount
                      )
             .outerjoin(Employees, emp_cond)
             )

    if month:
        query = query.filter(period.record_active_in_month(Departments, month))
    elif not include_history:
        query = query.filter(soft_delete.current(Departments))

    query = (query
             .group_by(Departments.dept_id, Departments.dept_name, Departments.del_flag,
                       Departments.create_time, Departments.delete_time)
             .order_by(Departments.dept_id)
             )

    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()

    items = [{"id": r.id,
              "name": r.name,
              "headcount": r.headcount,
              "del_flag": r.del_flag,
              "record_status": soft_delete.record_status(r),
              "is_history": r.del_flag == soft_delete.INACTIVE and r.delete_time is None,
              "is_deleted": r.del_flag == soft_delete.INACTIVE and r.delete_time is not None,
              "create_time": r.create_time.isoformat() if r.create_time else None,
              "delete_time": r.delete_time.isoformat() if r.delete_time else None,
              } for r in rows
             ]
    return items, total


def get_department(db: Session, dept_id: int, month: str = None):
    """未删除的部门；传 month 时取该月有效的部门。"""
    query = db.query(Departments).filter(Departments.dept_id == dept_id)
    if month:
        query = query.filter(period.record_active_in_month(Departments, month))
    else:
        query = query.filter(soft_delete.current(Departments))
    return query.first()


def get_department_by_name(db: Session, dept_name: str, exclude_id=None):
    query = (db.query(Departments)
             .filter(Departments.dept_name == dept_name,
                     soft_delete.current(Departments))
             )
    if exclude_id is not None:
        query = query.filter(Departments.dept_id != exclude_id)
    return query.first()


def count_active_employees(db: Session, dept_id: int, month: str = None) -> int:
    """部门人数：传 month 统计该月在岗人数，不传统计当前在职人数。"""
    cond = period.employee_active_in_month(month) if month else period.employee_current()
    return int(db.query(func.count(Employees.emp_id))
               .filter(Employees.dept_id == dept_id, cond)
               .scalar() or 0)


def sum_salary_cents(db: Session, dept_id: int, month: str) -> int:
    """部门某月薪资合计（分），只统计该月在岗员工的薪资。"""
    return int(db.query(func.coalesce(func.sum(Salaries.amount), 0))
               .join(Employees, and_(Employees.emp_code == Salaries.emp_code,
                                     period.employee_active_in_month(month)))
               .filter(Salaries.dept_id == dept_id, Salaries.sal_month == month)
               .scalar() or 0)


def count_anomaly_employees(db: Session, dept_id: int, month: str) -> int:
    """部门某月异常考勤人数，只统计该月在岗员工。"""
    start, end = period.month_range(month)
    count = (db.query(func.count(func.distinct(AttendanceRecords.emp_code)))
               .join(Employees, and_(Employees.emp_code == AttendanceRecords.emp_code,
                                     period.employee_active_in_month(month)))
               .filter(AttendanceRecords.dept_id == dept_id,
                       AttendanceRecords.record_statu.in_(("迟到", "缺勤")),
                       AttendanceRecords.record_date >= start,
                       AttendanceRecords.record_date < end
                       )
               .scalar()
             )
    return int(count or 0)


def create_department(db: Session, dept_name: str):
    dept = Departments(dept_name=dept_name, del_flag=soft_delete.CURRENT, create_time=datetime.now())
    try:
        db.add(dept)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("新增部门失败：dept_name=%s", dept_name)
        raise
    db.refresh(dept)
    logger.info("新增部门成功：dept_id=%s dept_name=%s", dept.dept_id, dept.dept_name)
    return dept


def update_department_name(db: Session, dept_id: int, dept_name: str):
    """软更新部门名称：先把旧名称存档成历史版本，再原地更新当前行（dept_id 不变）。"""
    dept = get_department(db, dept_id)
    if dept is None:
        return None

    # 数据库已去掉唯一约束，改名前在未删除范围内查重（排除自己）
    if get_department_by_name(db, dept_name, exclude_id=dept_id):
        raise HTTPException(status_code=409, detail="名称与现有部门重复")

    if dept.dept_name == dept_name:
        return dept

    old_name = dept.dept_name
    soft_delete.archive(db, dept)
    dept.dept_name = dept_name
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("更新部门失败：dept_id=%s dept_name=%s", dept_id, dept_name)
        raise
    db.refresh(dept)
    logger.info("更新部门成功：dept_id=%s %s -> %s", dept_id, old_name, dept_name)
    return dept


def delete_department(db: Session, dept_id: int):
    """软删除部门：del_flag='Y' + delete_time，历史数据保留。"""
    dept = get_department(db, dept_id)
    if dept is None:
        return None

    if count_active_employees(db, dept_id) > 0:
        raise HTTPException(status_code=409, detail="该部门仍有在职成员，无法删除")

    try:
        soft_delete.mark_deleted(dept)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("删除部门失败：dept_id=%s", dept_id)
        raise
    db.refresh(dept)
    logger.info("软删除部门成功：dept_id=%s dept_name=%s delete_time=%s",
                dept.dept_id, dept.dept_name, dept.delete_time)
    return dept
