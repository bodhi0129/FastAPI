from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from dao.employees_dao import period, soft_delete
from logger import get_logger
from model.departments_model import Departments
from model.employees_model import Employees
from model.salaries_model import Salaries

logger = get_logger(__name__)


def get_employee(db: Session, emp_code: str):
    """员工以 employees_model.Employees 为准（按 emp_code 查询，排除软更新产生的历史版本行）。"""
    return (db.query(Employees)
            .filter(Employees.emp_code == emp_code, soft_delete.in_use(Employees))
            .first())


def get_sal_by_id(db: Session, sal_id: int):
    return db.query(Salaries).filter(Salaries.sal_id == sal_id).first()


def last_salary_month(db: Session, emp_code: str):
    return db.query(func.max(Salaries.sal_month)).filter(Salaries.emp_code == emp_code).scalar()


def get_sal_by_emp_month(db: Session, emp_code: str, sal_month: str):
    return db.query(Salaries).filter(
        Salaries.emp_code == emp_code, Salaries.sal_month == sal_month
    ).first()


def create_sal(db: Session, emp_code: str, dept_id: int, sal_month: str, amount_cents: int) -> Salaries:
    """amount_cents 为整数分。"""
    sal = Salaries(emp_code=emp_code, dept_id=dept_id, sal_month=sal_month,
                   amount=amount_cents)
    try:
        db.add(sal)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("录入薪资失败：emp_code=%s month=%s", emp_code, sal_month)
        raise
    db.refresh(sal)
    logger.info("录入薪资成功：sal_id=%s emp_code=%s month=%s amount=%s",
                sal.sal_id, emp_code, sal_month, amount_cents)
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
    """薪资明细查询：按月份（缺省当月）、工号、部门、金额区间组合筛选。

    只返回“该月在职”员工的薪资记录，返回 (total, total_cents, rows)。
    """
    month = period.resolve_month(month)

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
         .join(Employees, and_(Employees.emp_code == Salaries.emp_code,
                               period.employee_active_in_month(month)))
         .outerjoin(Departments, Departments.dept_id == Salaries.dept_id)
         .filter(Salaries.sal_month == month))

    if emp_code is not None:
        q = q.filter(Salaries.emp_code == emp_code)
    if department_id is not None:
        q = q.filter(Salaries.dept_id == department_id)
    if min_cents is not None:
        q = q.filter(Salaries.amount >= min_cents)
    if max_cents is not None:
        q = q.filter(Salaries.amount <= max_cents)

    total = q.count()
    total_cents = q.with_entities(func.coalesce(func.sum(Salaries.amount), 0)).scalar()
    rows = q.order_by(Salaries.sal_id).offset((page - 1) * page_size).limit(page_size).all()
    return total, int(total_cents or 0), rows


def summary_by_department(db: Session, month: str = None, department_id=None):
    """某月各部门薪资汇总，只统计该月在岗员工。"""
    month = period.resolve_month(month)

    q = (db.query(Salaries.dept_id.label('dept_id'),
                  Departments.dept_name.label('dept_name'),
                  func.count(func.distinct(Salaries.emp_code)).label('headcount'),
                  func.coalesce(func.sum(Salaries.amount), 0).label('total_cents')
                  )
         .join(Employees, and_(Employees.emp_code == Salaries.emp_code,
                               period.employee_active_in_month(month)))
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
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("更正薪资失败：sal_id=%s", sal.sal_id)
        raise
    db.refresh(sal)
    logger.info("更正薪资成功：sal_id=%s amount=%s", sal.sal_id, amount_cents)
    return sal


def delete_sal(db: Session, sal: Salaries):
    sal_id = sal.sal_id
    try:
        db.delete(sal)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("删除薪资失败：sal_id=%s", sal_id)
        raise
    logger.info("删除薪资成功：sal_id=%s", sal_id)
