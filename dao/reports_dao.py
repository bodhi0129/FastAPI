from sqlalchemy import and_, func
from sqlalchemy.orm import Session
from dao.employees_dao import period, soft_delete
from model.attendance_records_model import AttendanceRecords
from model.departments_model import Departments
from model.employees_model import Employees
from model.roles_model import Roles
from model.salaries_model import Salaries

ANOMALY_STATUS = ('迟到', '缺勤')
VALID_STATUS = ('正常', '迟到', '缺勤')

# 兼容旧引用
month_range = period.month_range
month_bounds = period.month_bounds


def department_name(db: Session, dept_id):
    """部门名称；未指定部门或部门不存在时返回 None。"""
    if dept_id is None:
        return None
    return (db.query(Departments.dept_name)
              .filter(Departments.dept_id == dept_id,
                      soft_delete.in_use(Departments))
              .scalar())


def overview(db: Session, month: str, dept_id=None):
    """指定月份的人事概览；dept_id 为 None 时统计所有部门，否则只统计该部门。

    人数、薪资、异常只统计该月在岗员工；部门只统计该月有效的记录。
    """
    start, end = period.month_range(month)
    employee_active = period.employee_active_in_month(month)

    employee_query = (db.query(func.count(Employees.emp_id))
                      .filter(employee_active))

    department_query = (db.query(func.count(Departments.dept_id))
                        .filter(period.record_active_in_month(Departments, month)))

    salary_query = (db.query(func.coalesce(func.sum(Salaries.amount), 0))
                    .join(Employees, and_(Employees.emp_code == Salaries.emp_code,
                                          employee_active))
                    .filter(Salaries.sal_month == month))

    anomaly_query = (db.query(func.count(func.distinct(AttendanceRecords.emp_code)))
                     .join(Employees, and_(Employees.emp_code == AttendanceRecords.emp_code,
                                           employee_active))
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

    传 month 时按员工 create_time / delete_time 还原该月在岗人数；
    不传 month 时按当前在职（del_flag='N' 且 emp_status='在职'）统计。
    """
    if month:
        employee_join = and_(Employees.dept_id == Departments.dept_id,
                             period.employee_active_in_month(month))
        dept_filter = period.record_active_in_month(Departments, month)
    else:
        employee_join = and_(Employees.dept_id == Departments.dept_id,
                             period.employee_current())
        dept_filter = and_(soft_delete.current(Departments),
                           Departments.delete_time.is_(None))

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
    """指定月份各部门薪资合计（分）与发薪人数；只统计该月在岗员工。"""
    query = (db.query(Departments.dept_id.label('dept_id'),
                      Departments.dept_name.label('dept_name'),
                      func.coalesce(func.sum(Salaries.amount), 0).label('total_cents'),
                      func.count(func.distinct(Salaries.emp_code)).label('headcount'))
             .join(Salaries, Salaries.dept_id == Departments.dept_id)
             .join(Employees, and_(Employees.emp_code == Salaries.emp_code,
                                   period.employee_active_in_month(month)))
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
    """异常明细；只统计该月在岗员工，dept_id 为 None 时不限部门。"""
    start, end = period.month_range(month)

    query = (db.query(AttendanceRecords, Employees.emp_name, Departments.dept_name)
             .join(Employees, and_(Employees.emp_code == AttendanceRecords.emp_code,
                                   period.employee_active_in_month(month)))
             .join(Departments, Departments.dept_id == AttendanceRecords.dept_id)
             .filter(AttendanceRecords.record_statu.in_(ANOMALY_STATUS),
                     AttendanceRecords.record_date >= start,
                     AttendanceRecords.record_date < end)
             )
    if dept_id is not None:
        query = query.filter(AttendanceRecords.dept_id == dept_id)

    record_count = query.count()
    employee_count = query.with_entities(func.count(func.distinct(AttendanceRecords.emp_code))).scalar() or 0

    rows = (query.order_by(AttendanceRecords.record_date.desc(),
                           AttendanceRecords.emp_code.asc(),
                           AttendanceRecords.recode_id.asc())
                 .offset((page - 1) * page_size).limit(page_size).all()
            )

    return rows, int(record_count), int(employee_count)


def attendance_monthly(db: Session, dept_id, month: str):
    """按部门汇总某月考勤状态计数；只统计该月在岗员工。"""
    start, end = period.month_range(month)

    query = (db.query(Departments.dept_id.label('dept_id'),
                      Departments.dept_name.label('dept_name'),
                      AttendanceRecords.record_statu.label('status'),
                      func.count(func.distinct(AttendanceRecords.recode_id)).label('count'))
             .join(AttendanceRecords, AttendanceRecords.dept_id == Departments.dept_id)
             .join(Employees, and_(Employees.emp_code == AttendanceRecords.emp_code,
                                   period.employee_active_in_month(month)))
             .filter(AttendanceRecords.record_date >= start,
                     AttendanceRecords.record_date < end))
    if dept_id is not None:
        query = query.filter(Departments.dept_id == dept_id)

    return (query.group_by(Departments.dept_id, Departments.dept_name,
                           AttendanceRecords.record_statu)
                 .order_by(Departments.dept_id)
                 .all())


# ==================== 离职人员分析 ====================

def working_years(create_time, delete_time):
    """离职时的在职年限，返回 (年, 月, 天)。

    年按 365 天折算并保留 2 位小数；月按日历月计算（不足一个月向下取整）。
    """
    if create_time is None or delete_time is None:
        return None, None, None

    days = max((delete_time - create_time).days, 0)
    months = ((delete_time.year - create_time.year) * 12
              + (delete_time.month - create_time.month))
    if delete_time.day < create_time.day:
        months -= 1
    months = max(months, 0)
    return round(days / 365.0, 2), months, days


def _resigned_query(db: Session, month: str = None, role_id=None, dept_id=None):
    """离职人员（del_flag='Y' + delete_time 非空），不含调岗历史版本行。"""
    query = db.query(Employees).filter(soft_delete.deleted(Employees))

    if month:
        start_dt, end_dt = period.month_bounds(month)
        query = query.filter(Employees.delete_time >= start_dt,
                             Employees.delete_time < end_dt)
    if role_id is not None:
        query = query.filter(Employees.role_id == role_id)
    if dept_id is not None:
        query = query.filter(Employees.dept_id == dept_id)
    return query


def _name_maps(db: Session, role_ids, dept_ids):
    """批量取角色/部门名称（已删除的也返回名称）。"""
    role_map = {}
    if role_ids:
        rows = db.query(Roles.role_id, Roles.role_name).filter(Roles.role_id.in_(role_ids)).all()
        role_map = {row.role_id: row.role_name for row in rows}

    dept_map = {}
    if dept_ids:
        rows = (db.query(Departments.dept_id, Departments.dept_name)
                .filter(Departments.dept_id.in_(dept_ids)).all())
        dept_map = {row.dept_id: row.dept_name for row in rows}
    return role_map, dept_map


def resigned_summary(db: Session, month: str = None, role_id=None, dept_id=None):
    """离职人员数量，按角色和部门汇总（部门内附角色分布，供双层饼图使用）。

    month 为空时不限制离职时间（全部离职人员）；role_id / dept_id 为空时不限。
    """
    base = _resigned_query(db, month, role_id, dept_id)
    total = base.count()

    role_rows = (base.with_entities(Employees.role_id, func.count(Employees.emp_id))
                 .group_by(Employees.role_id).all())
    dept_rows = (base.with_entities(Employees.dept_id, func.count(Employees.emp_id))
                 .group_by(Employees.dept_id).all())
    detail_rows = (base.with_entities(Employees.dept_id, Employees.role_id,
                                      func.count(Employees.emp_id))
                   .group_by(Employees.dept_id, Employees.role_id).all())

    role_ids = {r[0] for r in role_rows if r[0] is not None}
    role_ids |= {d[1] for d in detail_rows if d[1] is not None}
    dept_ids = {d[0] for d in dept_rows if d[0] is not None}

    role_map, dept_map = _name_maps(db, role_ids, dept_ids)

    # 部门 -> 该部门内各角色的离职人数
    dept_roles = {}
    for did, rid, count in detail_rows:
        dept_roles.setdefault(did, []).append({"role_id": rid,
                                               "role_name": role_map.get(rid),
                                               "count": int(count)})
    for roles in dept_roles.values():
        roles.sort(key=lambda x: (-x["count"], x["role_id"] if x["role_id"] is not None else -1))

    by_role = [{"role_id": rid,
                "role_name": role_map.get(rid),
                "count": int(count)} for rid, count in role_rows]
    by_department = [{"department_id": did,
                      "department_name": dept_map.get(did),
                      "count": int(count),
                      "roles": dept_roles.get(did, [])} for did, count in dept_rows]

    by_role.sort(key=lambda x: (-x["count"], x["role_id"] if x["role_id"] is not None else -1))
    by_department.sort(key=lambda x: (-x["count"], x["department_id"] if x["department_id"] is not None else -1))

    return {"total": int(total), "by_role": by_role, "by_department": by_department}


def resigned_list(db: Session, month: str = None, role_id=None, dept_id=None,
                  page: int = 1, page_size: int = 20):
    """离职人员清单，含离职时的在职年限。"""
    base = _resigned_query(db, month, role_id, dept_id)
    total = base.count()

    rows = (base.order_by(Employees.delete_time.desc(), Employees.emp_id)
            .offset((page - 1) * page_size).limit(page_size).all())

    role_map, dept_map = _name_maps(db,
                                    [r.role_id for r in rows if r.role_id is not None],
                                    [r.dept_id for r in rows if r.dept_id is not None])

    items = []
    for row in rows:
        years, months, days = working_years(row.create_time, row.delete_time)
        items.append({"employee_id": row.emp_id,
                      "employee_no": row.emp_code,
                      "name": row.emp_name,
                      "department_id": row.dept_id,
                      "department_name": dept_map.get(row.dept_id),
                      "role_id": row.role_id,
                      "role_name": role_map.get(row.role_id),
                      "create_time": row.create_time.isoformat() if row.create_time else None,
                      "delete_time": row.delete_time.isoformat() if row.delete_time else None,
                      "work_years": years,
                      "work_months": months,
                      "work_days": days,
                      })
    return items, int(total)
