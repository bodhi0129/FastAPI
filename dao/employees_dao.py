import re
from datetime import date, datetime, time
from fastapi import HTTPException
from sqlalchemy import and_, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from logger import get_logger
from model.departments_model import Departments
from model.employees_model import Employees
from model.roles_model import Roles

logger = get_logger(__name__)
CURRENT = "N"
INACTIVE = "Y"


def current(model):
    """当前有效记录。"""
    return model.del_flag == CURRENT


def deleted(model):
    """已软删除的记录（del_flag='Y' 且 delete_time 有值；员工即离职）。"""
    return and_(model.del_flag == INACTIVE, model.delete_time.isnot(None))


def in_use(model):
    """当前记录 + 已删除记录：可以继续操作（如恢复）、可以参与关联查询。

    与 history() 相反，用于排除“更新时复制出来的历史版本行”，
    避免同一业务键在关联查询里出现多条。
    """
    return or_(model.del_flag == CURRENT, model.delete_time.isnot(None))


def is_history(row) -> bool:
    return row.del_flag == INACTIVE and row.delete_time is None


def is_deleted(row) -> bool:
    return row.del_flag == INACTIVE and row.delete_time is not None


def record_status(row) -> str:
    """记录状态：current 当前 / history 历史版本（调岗）/ deleted 已删除（离职）。"""
    if is_history(row):
        return "history"
    if is_deleted(row):
        return "deleted"
    return "current"


def archive(db, row):
    """把 row 的当前内容复制成一条历史版本行（不提交事务）。

    历史版本使用新的自增主键，del_flag 置 'Y'、delete_time 置空（员工即调岗记录），
    create_time 沿用原值，表示该版本从建档起一直有效到被本次更新替代。

    调用方负责和后续的字段修改放在同一个事务里 commit。
    """
    model = type(row)
    table = model.__table__
    pk_name = next(iter(table.primary_key.columns)).key

    data = {col.key: getattr(row, col.key)
            for col in table.columns
            if col.key != pk_name}
    data["del_flag"] = INACTIVE
    data["delete_time"] = None

    snapshot = model(**data)
    db.add(snapshot)
    return snapshot


def mark_deleted(row, when: datetime = None):
    """把 row 标记为已删除（员工即离职），返回 row 本身。"""
    row.del_flag = INACTIVE
    row.delete_time = when or datetime.now()
    return row


MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MIN_YEAR = 1900
MAX_YEAR = 2999

# 员工 emp_status 字段的取值
EMP_ON_JOB = "在职"
EMP_LEFT = "离职"


def check_month(month: str) -> str:
    """校验月份格式 yyyy-MM，非法时返回 422。"""
    if (not isinstance(month, str) or not MONTH_RE.match(month)
            or not (MIN_YEAR <= int(month[:4]) <= MAX_YEAR)):
        raise HTTPException(status_code=422, detail="月份格式错误，应为 yyyy-MM")
    return month


def resolve_month(month: str = None) -> str:
    """月份缺省为当前月（薪资、考勤、报表使用）。"""
    return date.today().strftime("%Y-%m") if month is None else check_month(month)


def month_range(month: str):
    """yyyy-MM -> [当月 1 日, 次月 1 日) 的 date 边界。"""
    year, mon = int(month[:4]), int(month[5:7])
    start = date(year, mon, 1)
    end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
    return start, end


def month_bounds(month: str):
    """yyyy-MM -> [当月 1 日 0 点, 次月 1 日 0 点) 的 datetime 边界。"""
    start, end = month_range(month)
    return datetime.combine(start, time.min), datetime.combine(end, time.min)


def employee_current():
    """当前在职员工（不传月份时的默认人员范围）。"""
    return and_(soft_delete.current(Employees), Employees.emp_status == EMP_ON_JOB)


def employee_active_in_month(month: str):
    """某月在职的员工：建档在月末之前，且未离职或离职时间不早于月初。

    调岗历史版本行（del_flag='Y' 且 delete_time 为空）不会被算作在职。
    """
    start_dt, end_dt = month_bounds(month)
    return and_(
        Employees.create_time < end_dt,
        or_(and_(Employees.delete_time.is_(None),
                 Employees.del_flag == soft_delete.CURRENT),
            Employees.delete_time >= start_dt),
    )


def record_active_in_month(model, month: str):
    """某月有效的部门/角色：排除被软更新替代的历史版本行。"""
    start_dt, end_dt = month_bounds(month)
    return and_(
        model.create_time < end_dt,
        or_(model.delete_time.is_(None), model.delete_time >= start_dt),
        soft_delete.in_use(model),
    )


def employee_active(db, emp_code: str, month: str) -> bool:
    """该工号在某月是否在职（存在在岗记录）。"""
    return (db.query(Employees.emp_id)
            .filter(Employees.emp_code == emp_code,
                    employee_active_in_month(month))
            .first()) is not None


# ==================== 月份 / 在职条件 ====================


class _PeriodNamespace:
    EMP_ON_JOB = EMP_ON_JOB
    EMP_LEFT = EMP_LEFT
    check_month = staticmethod(check_month)
    resolve_month = staticmethod(resolve_month)
    month_range = staticmethod(month_range)
    month_bounds = staticmethod(month_bounds)
    employee_current = staticmethod(employee_current)
    employee_active_in_month = staticmethod(employee_active_in_month)
    record_active_in_month = staticmethod(record_active_in_month)
    employee_active = staticmethod(employee_active)


period = _PeriodNamespace()


class _SoftDeleteNamespace:
    CURRENT = CURRENT
    INACTIVE = INACTIVE
    current = staticmethod(current)
    deleted = staticmethod(deleted)
    in_use = staticmethod(in_use)
    is_history = staticmethod(is_history)
    is_deleted = staticmethod(is_deleted)
    record_status = staticmethod(record_status)
    archive = staticmethod(archive)
    mark_deleted = staticmethod(mark_deleted)


soft_delete = _SoftDeleteNamespace()


# ==================== 员工业务 ====================

def employee_to_dict(emp: Employees, dept_name=None, role_name=None) -> dict:
    return {"id": emp.emp_id,
            "employee_no": emp.emp_code,
            "name": emp.emp_name,
            "position": emp.job,
            "department_id": emp.dept_id,
            "department_name": dept_name,
            "role_id": emp.role_id,
            "role_name": role_name,
            "emp_status": emp.emp_status,                # 在职 / 离职
            "del_flag": emp.del_flag,
            "record_status": soft_delete.record_status(emp),
            "is_history": soft_delete.is_history(emp),
            "is_deleted": soft_delete.is_deleted(emp),
            "create_time": emp.create_time.isoformat() if emp.create_time else None,
            "delete_time": emp.delete_time.isoformat() if emp.delete_time else None,
            }


def query_employees(db: Session,
                    employee_no=None,
                    name=None,
                    department_id=None,
                    role_id=None,
                    month: str = None,
                    emp_status: str = None,
                    include_history: bool = False,
                    page: int = 1,
                    page_size: int = 20):
    """员工分页查询。

    - emp_status：前端固定传“在职”或“离职”，按 emp_status 字段过滤；
    - month：传月份时只查该月在岗员工；不传时排除调岗历史版本行；
    - include_history：不传月份时返回全部版本。
    """
    query = (db.query(Employees, Departments.dept_name, Roles.role_name)
             .outerjoin(Departments, Departments.dept_id == Employees.dept_id)
             .outerjoin(Roles, Roles.role_id == Employees.role_id)
             )

    if month:
        query = query.filter(period.employee_active_in_month(month))
    elif not include_history:
        query = query.filter(soft_delete.in_use(Employees))

    if emp_status:
        query = query.filter(Employees.emp_status == emp_status)
    elif include_history:
        pass
    elif emp_status == "N":
        query = query.filter(soft_delete.deleted(Employees),
                             Employees.emp_status == period.EMP_LEFT)
    else:
        query = query.filter(period.employee_current())

    if employee_no:
        query = query.filter(Employees.emp_code == employee_no)
    if name:
        query = query.filter(Employees.emp_name.like(f"%{name}%"))
    if department_id is not None:
        query = query.filter(Employees.dept_id == department_id)
    if role_id is not None:
        query = query.filter(Employees.role_id == role_id)

    total = query.count()
    order = (Employees.emp_code, Employees.emp_id) if include_history else (Employees.emp_id,)
    rows = (query.order_by(*order)
            .offset((page - 1) * page_size)
            .limit(page_size).all()
            )

    items = [employee_to_dict(emp, dept_name, role_name) for emp, dept_name, role_name in rows]
    return items, total


def get_employee(db: Session, emp_id: int):
    """按主键取员工（含历史版本/已删除，用于查看详情）。"""
    return db.query(Employees).filter(Employees.emp_id == emp_id).first()


def get_editable_employee(db: Session, emp_id: int):
    """可修改/删除的员工：当前记录或已删除（离职）记录；历史版本不允许再改。"""
    return (db.query(Employees)
            .filter(Employees.emp_id == emp_id, soft_delete.in_use(Employees))
            .first()
            )


def get_by_no(db: Session, employee_no: str):
    """按工号取员工（排除历史版本，用于工号查重与关联取数）。"""
    return (db.query(Employees)
            .filter(Employees.emp_code == employee_no, soft_delete.in_use(Employees))
            .first()
            )


def employee_history(db: Session, emp_code: str):
    """某工号的全部版本，便于查看历史数据。

    排序：最新状态（主键最小的原始行）在最前，其余历史版本按产生顺序倒序。
    """
    rows = (db.query(Employees)
            .filter(Employees.emp_code == emp_code)
            .order_by(Employees.emp_id)
            .all()
            )
    if rows:
        rows = [rows[0]] + sorted(rows[1:], key=lambda row: row.emp_id, reverse=True)
    return [employee_to_dict(row,
                             department_name(db, row.dept_id),
                             role_name(db, row.role_id))
            for row in rows]


def department_name(db: Session, dept_id):
    """部门名称：已删除的部门也返回名称，方便历史数据展示。"""
    if dept_id is None:
        return None
    dept = (db.query(Departments)
            .filter(Departments.dept_id == dept_id, soft_delete.in_use(Departments))
            .first()
            )
    return dept.dept_name if dept else None


def role_name(db: Session, role_id):
    """角色名称：已删除的角色也返回名称，方便历史数据展示。"""
    if role_id is None:
        return None
    role = (db.query(Roles)
            .filter(Roles.role_id == role_id, soft_delete.in_use(Roles))
            .first()
            )
    return role.role_name if role else None


def create_employee(db: Session,
                    employee_no: str,
                    name: str,
                    position: str,
                    department_id: int,
                    role_id: int,
                    emp_status: str = "在职"):
    now = datetime.now()
    # 在职 -> emp_status='在职'、del_flag='N'；离职 -> emp_status='离职'、del_flag='Y' + delete_time
    if emp_status == "离职":
        status_text, del_flag, delete_time = EMP_LEFT, soft_delete.INACTIVE, now
    else:
        status_text, del_flag, delete_time = EMP_ON_JOB, soft_delete.CURRENT, None

    emp = Employees(emp_code=employee_no,
                    emp_name=name,
                    job=position or "",
                    dept_id=department_id,
                    role_id=role_id,
                    emp_status=status_text,
                    del_flag=del_flag,
                    create_time=now,
                    delete_time=delete_time)
    try:
        db.add(emp)
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.warning("新增员工失败（数据冲突）：emp_code=%s", employee_no)
        raise HTTPException(status_code=409, detail="工号已存在")
    except Exception:
        db.rollback()
        logger.exception("新增员工失败：emp_code=%s name=%s", employee_no, name)
        raise
    db.refresh(emp)
    logger.info("新增员工成功：emp_id=%s emp_code=%s", emp.emp_id, emp.emp_code)
    return emp


def apply_status(emp: Employees, emp_status: str):
    """在职状态变更（不提交事务）。

    emp_status 为业务状态：Y 在职、N 离职。
    - 在职：emp_status='在职'，del_flag='N'（当前），delete_time 清空；
    - 离职：emp_status='离职'，del_flag='Y'（非当前），delete_time 写入离职时间；
      已离职且已有时间时保留原值，重复操作幂等。
    """
    if emp_status == "离职":
        if emp.delete_time is None:
            emp.delete_time = datetime.now()
        emp.emp_status = EMP_LEFT
        emp.del_flag = soft_delete.INACTIVE
    else:
        emp.emp_status = EMP_ON_JOB
        emp.del_flag = soft_delete.CURRENT
        emp.delete_time = None
    return emp


def set_status(db: Session, emp: Employees, emp_status: str):
    """设置在职状态：Y 在职、N 离职（离职即软删除）。"""
    apply_status(emp, emp_status)
    return save(db, emp)


def update_employee(db: Session, emp: Employees, changes: dict, emp_status: str = None):
    """软更新：先把当前状态存档为历史版本，再原地更新当前行。

    changes 为字段名 -> 新值；emp_status 为在职状态变更（Y/N），
    状态本身不产生历史版本（离职/恢复直接改当前行的 del_flag + delete_time）。
    """
    # 过滤掉与当前值相同的字段，避免产生内容重复的历史版本
    real_changes = {field: value for field, value in changes.items()
                    if getattr(emp, field) != value}
    if not real_changes and emp_status is None:
        return emp

    if real_changes:
        soft_delete.archive(db, emp)

    for field, value in real_changes.items():
        setattr(emp, field, value)
    if emp_status is not None:
        apply_status(emp, emp_status)

    saved = save(db, emp)
    logger.info("更新员工成功：emp_id=%s 字段=%s 状态=%s",
                saved.emp_id, sorted(real_changes.keys()), emp_status or saved.del_flag)
    return saved


def save(db: Session, emp: Employees):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.warning("保存员工失败（数据冲突）：emp_code=%s", emp.emp_code)
        raise HTTPException(status_code=409, detail="工号已存在")
    except Exception:
        db.rollback()
        logger.exception("保存员工失败：emp_code=%s", emp.emp_code)
        raise
    db.refresh(emp)
    return emp