from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from model.attendance_records_model import AttendanceRecords
from model.departments_model import Departments
from model.employees_model import Employees

VALID_STATUS = ("正常", "迟到", "缺勤")


def record_to_dict(row):
    return {"id": row.recode_id,
            "employee_code": row.emp_code,
            "department_id": row.dept_id,
            "date": row.record_date.isoformat(),
            "status": row.record_statu
            }


def get_employee(db: Session, emp_code: str):
    return db.query(Employees).filter(Employees.emp_code == emp_code).first()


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
        raise HTTPException(status_code=409, detail="该员工当日已有记录") from None
    except Exception:
        db.rollback()
        raise
    db.refresh(row)
    return row


def query_attendance(db: Session, 
                     emp_code=None, 
                     department_id=None, 
                     date_from=None,
                     date_to=None, 
                     status=None, 
                     page: int = 1, 
                     page_size: int = 20):
    query = (db.query(AttendanceRecords.recode_id.label("id"),
                      AttendanceRecords.emp_code.label("emp_code"),
                      Employees.emp_name.label("emp_name"),
                      AttendanceRecords.dept_id.label("dept_id"),
                      Departments.dept_name.label("dept_name"),
                      AttendanceRecords.record_date.label("record_date"),
                      AttendanceRecords.record_statu.label("record_statu")
                      )
             .join(Employees, Employees.emp_code == AttendanceRecords.emp_code)
             .outerjoin(Departments, Departments.dept_id == AttendanceRecords.dept_id)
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
        raise
    db.refresh(row)
    return row


def delete_attendance(db: Session, row: AttendanceRecords):
    try:
        db.delete(row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return row
