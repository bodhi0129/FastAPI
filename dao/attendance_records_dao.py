from fastapi import HTTPException
from sqlalchemy import and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from dao.employees_dao import period, soft_delete
from logger import get_logger
from model.attendance_records_model import AttendanceRecords
from model.departments_model import Departments
from model.employees_model import Employees

logger = get_logger(__name__)

VALID_STATUS = ("正常", "迟到", "缺勤")


def record_to_dict(row):
    return {"id": row.recode_id,
            "employee_code": row.emp_code,
            "department_id": row.dept_id,
            "date": row.record_date.isoformat(),
            "status": row.record_statu
            }


def get_employee(db: Session, emp_code: str):
    return (db.query(Employees)
            .filter(Employees.emp_code == emp_code, soft_delete.in_use(Employees))
            .first()
            )


def get_department_name(db: Session, dept_id: int):
    row = db.query(Departments).filter(Departments.dept_id == dept_id).first()
    return row.dept_name if row else None


def get_attendance(db: Session, recode_id: int):
    return db.query(AttendanceRecords).filter(AttendanceRecords.recode_id == recode_id).first()


def get_by_emp_date(db: Session, emp_code: str, record_date):
    return (db.query(AttendanceRecords).filter(AttendanceRecords.emp_code == emp_code,
                                               AttendanceRecords.record_date == record_date).first()
            )


def create_attendance(db: Session, emp_code: str, dept_id: int, record_date, status: str):
    row = AttendanceRecords(emp_code=emp_code, 
                            dept_id=dept_id,
                            record_date=record_date, 
                            record_statu=status)
    try:
        db.add(row)
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.warning("录入考勤失败（当日重复）：emp_code=%s date=%s", emp_code, record_date)
        raise HTTPException(status_code=409, detail="该员工当日已有记录") from None
    except Exception:
        db.rollback()
        logger.exception("录入考勤失败：emp_code=%s date=%s", emp_code, record_date)
        raise
    db.refresh(row)
    logger.info("录入考勤成功：recode_id=%s emp_code=%s date=%s status=%s",
                row.recode_id, emp_code, record_date, status)
    return row


def query_attendance(db: Session, 
                     emp_code=None, 
                     department_id=None, 
                     month: str = None,
                     date_from=None,
                     date_to=None, 
                     status=None, 
                     page: int = 1, 
                     page_size: int = 20):
    month = period.resolve_month(month)
    month_start, month_end = period.month_range(month)

    query = (db.query(AttendanceRecords.recode_id.label("id"),
                      AttendanceRecords.emp_code.label("emp_code"),
                      Employees.emp_name.label("emp_name"),
                      AttendanceRecords.dept_id.label("dept_id"),
                      Departments.dept_name.label("dept_name"),
                      AttendanceRecords.record_date.label("record_date"),
                      AttendanceRecords.record_statu.label("record_statu")
                      )
             .join(Employees, and_(Employees.emp_code == AttendanceRecords.emp_code,
                                   period.employee_active_in_month(month)))
             .outerjoin(Departments, Departments.dept_id == AttendanceRecords.dept_id)
             .filter(AttendanceRecords.record_date >= month_start,
                     AttendanceRecords.record_date < month_end)
             )

    if emp_code is not None:
        query = query.filter(AttendanceRecords.emp_code == emp_code)
    if department_id is not None:
        query = query.filter(AttendanceRecords.dept_id == department_id)
    if date_from is not None:
        query = query.filter(AttendanceRecords.record_date >= date_from)
    if date_to is not None:
        query = query.filter(AttendanceRecords.record_date <= date_to)
    if status is not None:
        query = query.filter(AttendanceRecords.record_statu == status)

    total = query.count()
    rows = (query.order_by(AttendanceRecords.record_date.desc(),
                           AttendanceRecords.recode_id.desc())
                 .offset((page - 1) * page_size).limit(page_size).all())

    items = [{"id": r.id,
              "employee_no": r.emp_code,
              "name": r.emp_name,
              "department_id": r.dept_id,
              "department_name": r.dept_name,
              "date": r.record_date.isoformat(),
              "status": r.record_statu,
              } for r in rows
             ]
    return items, total


def update_status(db: Session, row: AttendanceRecords, status: str):
    row.record_statu = status
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("更正考勤失败：recode_id=%s", row.recode_id)
        raise
    db.refresh(row)
    logger.info("更正考勤成功：recode_id=%s status=%s", row.recode_id, status)
    return row


def delete_attendance(db: Session, row: AttendanceRecords):
    recode_id = row.recode_id
    try:
        db.delete(row)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("删除考勤失败：recode_id=%s", recode_id)
        raise
    logger.info("删除考勤成功：recode_id=%s", recode_id)
    return row
