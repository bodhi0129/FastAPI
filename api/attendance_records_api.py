from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from dao import attendance_records_dao
from dao.employees_dao import period
from database import get_db
from schema.attendance_records_request import AttendanceCreate, AttendanceUpdate

attend_router = APIRouter()

VALID_STATUS = attendance_records_dao.VALID_STATUS


def check_status(status: str) -> str:
    if status not in VALID_STATUS:
        raise HTTPException(status_code=422, detail="状态只能是 正常 / 迟到 / 缺勤")
    return status


def record_to_dict(row):
    return {
        'id': row.recode_id,
        'employee_code': row.emp_code,
        'department_id': row.dept_id,
        'date': row.record_date.isoformat(),
        'status': row.record_statu,
    }


@attend_router.post('')
def create_attendance(data: AttendanceCreate, db: Session = Depends(get_db)):
    check_status(data.status)

    if data.date > date.today():
        raise HTTPException(status_code=422, detail="考勤日期不能晚于今天")

    employee = attendance_records_dao.get_employee(db, data.emp_code)
    if employee is None:
        raise HTTPException(status_code=404, detail="员工不存在")

    if attendance_records_dao.get_by_emp_date(db, data.emp_code, data.date):
        raise HTTPException(status_code=409, detail="该员工当日已有记录")

    row = attendance_records_dao.create_attendance(
        db, data.emp_code, employee.dept_id, data.date, data.status)

    return {'code': 200, 'message': '录入成功', 'data': record_to_dict(row)}


@attend_router.get('')
def query_attendance(emp_code: Optional[str] = None,
                     department_id: Optional[int] = None,
                     month: Optional[str] = Query(None, description="月份 yyyy-MM，默认当月"),
                     date_from: Optional[date] = None,
                     date_to: Optional[date] = None,
                     status: Optional[str] = None,
                     page: int = 1,
                     page_size: int = 20,
                     db: Session = Depends(get_db),
                     ):
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")

    month = period.resolve_month(month)

    if status is not None:
        check_status(status)

    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="日期区间颠倒")

    items, total = attendance_records_dao.query_attendance(db,
                                                           emp_code=emp_code,
                                                           department_id=department_id,
                                                           month=month,
                                                           date_from=date_from,
                                                           date_to=date_to,
                                                           status=status,
                                                           page=page,
                                                           page_size=page_size
                                                           )

    return {'code': 200,
            'message': '操作成功',
            'data': {'items': items, 'total': total, 'month': month,
                     'page': page, 'page_size': page_size}}


@attend_router.get('/{recode_id}')
def get_attendance(recode_id: int,
                   month: Optional[str] = Query(None, description="月份 yyyy-MM；传月份时校验记录是否属于该月"),
                   db: Session = Depends(get_db)):
    row = attendance_records_dao.get_attendance(db, recode_id)

    if row is None:
        raise HTTPException(status_code=404, detail="考勤记录不存在")

    if month is not None:
        month = period.check_month(month)
        month_start, month_end = period.month_range(month)
        if not (month_start <= row.record_date < month_end):
            raise HTTPException(status_code=404, detail="该考勤记录不在指定月份")

    employee = attendance_records_dao.get_employee(db, row.emp_code)

    data = record_to_dict(row)
    data['employee_name'] = employee.emp_name if employee else None
    data['department_name'] = attendance_records_dao.get_department_name(db, row.dept_id)
    data['month'] = month
    return {'code': 200, 'message': '操作成功', 'data': data}


@attend_router.patch('/{recode_id}')
def update_attendance(recode_id: int, data: AttendanceUpdate,db: Session = Depends(get_db)):
    check_status(data.status)

    row = attendance_records_dao.get_attendance(db, recode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="考勤记录不存在")

    row = attendance_records_dao.update_status(db, row, data.status)
    return {'code': 200, 'message': '更正成功', 'data': record_to_dict(row)}


@attend_router.delete('/{recode_id}')
def delete_attendance(recode_id: int, db: Session = Depends(get_db)):
    row = attendance_records_dao.get_attendance(db, recode_id)
    if row is None:
        raise HTTPException(status_code=404, detail="考勤记录不存在")

    attendance_records_dao.delete_attendance(db, row)
    return {'code': 200, 'message': '删除成功', 'data': {'deleted': True}}
