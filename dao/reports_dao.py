from datetime import date, datetime, time

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session
from model.attendance_records_model import AttendanceRecords
from model.departments_model import Departments
from model.employees_model import Employees
from model.salaries_model import Salaries

ANOMALY_STATUS = ('迟到', '缺勤')
VALID_STATUS = ('正常', '迟到', '缺勤')


def month_range(month: str):
    year, mon = int(month[:4]), int(month[5:7])
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start, end


def month_bounds(month: str):
    """yyyy-MM → [当月 1 日 0 点, 次月 1 日 0 点) 的 datetime 边界。"""
    start, end = month_range(month)
    return datetime.combine(start, time.min), datetime.combine(end, time.min)


def department_name(db: Session, dept_id):
    """部门名称；未指定部门或部门不存在时返回 None。"""
    if dept_id is None:
        return None
    return (db.query(Departments.dept_name)
              .filter(Departments.dept_id == dept_id)
              .scalar())


def active_in_month(start_dt: datetime, end_dt: datetime):
    return and_(
        Employees.create_time < end_dt,
        or_(and_(Employees.delete_time.is_(None), Employees.del_flag == 'Y'),
            Employees.delete_time >= start_dt),
    )


def overview(db: Session, month: str, dept_id=None):
    """指定月份的人事概览；dept_id 为 None 时统计所有部门，否则只统计该部门。"""
    start, end = month_range(month)
    start_dt, end_dt = month_bounds(month)

    employee_query = (db.query(func.count(Employees.emp_id))
                        .filter(active_in_month(start_dt, end_dt)))

    department_query = (db.query(func.count(Departments.dept_id))
                          .filter(Departments.create_time < end_dt,
                                  or_(Departments.delete_time.is_(None),
                                      Departments.delete_time >= start_dt)))

    salary_query = (db.query(func.coalesce(func.sum(Salaries.amount), 0))
                    .filter(Salaries.sal_month == month))

    anomaly_query = (db.query(func.count(func.distinct(AttendanceRecords.emp_code)))
                       .filter(AttendanceRecords.record_statu.in_(ANOMALY_STATUS),
                               AttendanceRecords.record_date >= start,
                               AttendanceRecords.record_date < end))

    if dept_id is not None:
        employee_query = employee_query.filter(Employees.dept_id == dept_id)
        department_query = department_query.filter(Departments.dept_id == dept_id)
        salary_query = salary_query.filter(Salaries.dept_id == dept_id)
        anomaly_query = anomaly_query.filter(AttendanceRecords.dept_id == dept_id)

    headcount = employee_query.scalar() or 0
    department_count = department_query.scalar() or 0
    salary_cents = salary_query.scalar() or 0
    anomaly_employees = anomaly_query.scalar() or 0

    return int(headcount), int(department_count), int(salary_cents), int(anomaly_employees)


def department_headcount(db: Session, month: str = None, dept_id=None):
    """各部门在职人数，按人数倒序。

    传 month 时按员工 create_time / delete_time 还原该月在职人数；
    dept_id 为 None 时统计所有部门，否则只统计指定部门。
    不传 month 时按当前档案（del_flag='Y'）统计。
    """
    if month:
        start_dt, end_dt = month_bounds(month)
        employee_join = and_(Employees.dept_id == Departments.dept_id,
                             active_in_month(start_dt, end_dt))
        dept_filter = and_(Departments.create_time < end_dt,
                           or_(Departments.delete_time.is_(None),
                               Departments.delete_time >= start_dt))
    else:
        employee_join = and_(Employees.dept_id == Departments.dept_id,
                             Employees.del_flag == 'Y')
        dept_filter = Departments.delete_time.is_(None)

    if dept_id is not None:
        dept_filter = and_(dept_filter, Departments.dept_id == dept_id)

    rows = (db.query(Departments.dept_id.label('dept_id'),
                     Departments.dept_name.label('dept_name'),
                     func.count(Employees.emp_id).label('headcount'))
              .outerjoin(Employees, employee_join)
              .filter(dept_filter)
              .group_by(Departments.dept_id, Departments.dept_name)
              .order_by(func.count(Employees.emp_id).desc(), Departments.dept_id)
              .all())

    return [{'department_id': r.dept_id,
             'name': r.dept_name,
             'department_name': r.dept_name,
             'headcount': int(r.headcount or 0)} for r in rows]


def salary_by_department(db: Session, month: str, dept_id=None):
    """指定月份各部门薪资合计（分）与发薪人数；dept_id 为 None 时统计所有部门。"""
    query = (db.query(Departments.dept_id.label('dept_id'),
                      Departments.dept_name.label('dept_name'),
                      func.coalesce(func.sum(Salaries.amount), 0).label('total_cents'),
                      func.count(func.distinct(Salaries.emp_code)).label('headcount'))
             .join(Salaries, Salaries.dept_id == Departments.dept_id)
             .filter(Salaries.sal_month == month))
    if dept_id is not None:
        query = query.filter(Salaries.dept_id == dept_id)

    rows = (query.group_by(Departments.dept_id, Departments.dept_name)
                 .order_by(func.sum(Salaries.amount).desc(), Departments.dept_id)
                 .all())

    return [{'department_id': r.dept_id,
             'name': r.dept_name,
             'total_cents': int(r.total_cents or 0),
             'headcount': int(r.headcount or 0)}
            for r in rows]


def attendance_anomalies(db: Session,
                         dept_id,
                         month: str,
                         page: int = 1,
                         page_size: int = 20):
    """异常明细；dept_id 为 None 时不限部门，返回全部部门数据并带部门名称。"""
    start, end = month_range(month)

    query = (db.query(AttendanceRecords, Employees.emp_name, Departments.dept_name)
             .join(Employees, Employees.emp_code == AttendanceRecords.emp_code)
             .join(Departments, Departments.dept_id == AttendanceRecords.dept_id)
             .filter(AttendanceRecords.record_statu.in_(ANOMALY_STATUS),
                     AttendanceRecords.record_date >= start,
                     AttendanceRecords.record_date < end)
             )
    if dept_id is not None:
        query = query.filter(AttendanceRecords.dept_id == dept_id)

    record_count = query.count()
    employee_count = query.with_entities(func.count(func.distinct(AttendanceRecords.emp_code))).scalar() or 0

    rows = (query.order_by(AttendanceRecords.record_date.desc(), AttendanceRecords.recode_id.desc())
                 .offset((page - 1) * page_size).limit(page_size).all()
            )

    return rows, int(record_count), int(employee_count)


def attendance_monthly(db: Session, dept_id, month: str):
    """按部门汇总某月考勤状态计数；dept_id 为 None 时汇总所有有记录的部门。

    只返回该月存在考勤记录的部门，未传 department_id 也不补 0；
    传 department_id 时只统计该部门。
    """
    start, end = month_range(month)

    query = (db.query(Departments.dept_id.label('dept_id'),
                      Departments.dept_name.label('dept_name'),
                      AttendanceRecords.record_statu.label('status'),
                      func.count(AttendanceRecords.recode_id).label('count'))
             .join(AttendanceRecords, AttendanceRecords.dept_id == Departments.dept_id)
             .filter(AttendanceRecords.record_date >= start,
                     AttendanceRecords.record_date < end))
    if dept_id is not None:
        query = query.filter(Departments.dept_id == dept_id)

    return (query.group_by(Departments.dept_id, Departments.dept_name,
                           AttendanceRecords.record_statu)
                 .order_by(Departments.dept_id)
                 .all())
