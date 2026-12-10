from sqlalchemy import func
from sqlalchemy.orm import Session

from model.departments_model import Departments
from model.employees_model import Employees
from model.salaries_model import Salaries


def get_employee(db: Session, emp_code: str):
    """员工以 employees_model.Employees 为准（主键是 emp_id，按 emp_code 唯一键查询）。"""
    return db.query(Employees).filter(Employees.emp_code == emp_code).first()


def get_sal_by_id(db: Session, sal_id: int):
    return db.query(Salaries).filter(Salaries.sal_id == sal_id).first()


def get_sal_by_emp_month(db: Session, emp_code: str, sal_month: str):
    return db.query(Salaries).filter(
        Salaries.emp_code == emp_code, Salaries.sal_month == sal_month
    ).first()


def create_sal(db: Session, emp_code: str, dept_id: int, sal_month: str, amount_cents: int) -> Salaries:
    """amount_cents 为整数分。"""
    sal = Salaries(emp_code=emp_code, dept_id=dept_id, sal_month=sal_month,
                   amount=amount_cents)
    db.add(sal)
    db.commit()
    db.refresh(sal)
    return sal


def get_latest_sal(db: Session, emp_code: str, month: str = None):
    """该员工 sal_id 最大的一条；传 month 则限定到某个月"""
    q = db.query(Salaries).filter(Salaries.emp_code == emp_code)
    if month is not None:
        q = q.filter(Salaries.sal_month == month)
    return q.order_by(Salaries.sal_id.desc()).first()


def get_sals_by_emp_month(db: Session, emp_code: str, sal_month: str):
    """取某员工某月份的全部记录，按 sal_id 倒序（第一条就是最大的）"""
    return db.query(Salaries).filter(
        Salaries.emp_code == emp_code, Salaries.sal_month == sal_month
    ).order_by(Salaries.sal_id.desc()).all()


def query_salaries(db: Session, emp_code=None, department_id=None, month=None,
                   min_cents=None, max_cents=None, page: int = 1, page_size: int = 20):
    """薪资明细查询：按工号、部门、月份、金额区间组合筛选。

    返回 (total, total_cents, rows)；total_cents 只统计命中记录。
    """
    q = (db.query(
            Salaries.sal_id.label('id'),
            Employees.emp_id.label('employee_id'),
            Salaries.emp_code.label('emp_code'),
            Employees.emp_name.label('emp_name'),
            Salaries.dept_id.label('dept_id'),
            Departments.dept_name.label('dept_name'),
            Salaries.sal_month.label('sal_month'),
            Salaries.amount.label('amount_cents'),
         )
         .join(Employees, Employees.emp_code == Salaries.emp_code)
         .outerjoin(Departments, Departments.dept_id == Salaries.dept_id))

    if emp_code is not None:
        q = q.filter(Salaries.emp_code == emp_code)
    if department_id is not None:
        q = q.filter(Salaries.dept_id == department_id)
    if month is not None:
        q = q.filter(Salaries.sal_month == month)
    if min_cents is not None:
        q = q.filter(Salaries.amount >= min_cents)
    if max_cents is not None:
        q = q.filter(Salaries.amount <= max_cents)

    total = q.count()
    total_cents = q.with_entities(func.coalesce(func.sum(Salaries.amount), 0)).scalar()
    rows = q.order_by(Salaries.sal_id).offset((page - 1) * page_size).limit(page_size).all()
    return total, int(total_cents or 0), rows


def summary_by_department(db: Session, month: str, department_id=None):
    q = (db.query(Salaries.dept_id.label('dept_id'),
                  Departments.dept_name.label('dept_name'),
                  func.count(func.distinct(Salaries.emp_code)).label('headcount'),
                  func.coalesce(func.sum(Salaries.amount), 0).label('total_cents')
                  )
         .outerjoin(Departments, Departments.dept_id == Salaries.dept_id)
         .filter(Salaries.sal_month == month)
         )

    if department_id is not None:
        q = q.filter(Salaries.dept_id == department_id)

    return (q.group_by(Salaries.dept_id, Departments.dept_name)
            .order_by(Salaries.dept_id)
            .all())


def update_amount(db: Session, sal: Salaries, amount_cents: int) -> Salaries:
    sal.amount = amount_cents
    db.commit()
    db.refresh(sal)
    return sal


def delete_sal(db: Session, sal: Salaries):
    db.delete(sal)
    db.commit()
