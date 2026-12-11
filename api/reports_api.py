from decimal import ROUND_HALF_UP, Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from dao import reports_dao
from dao.employees_dao import period
from database import get_db

reports_router = APIRouter()

HUNDRED = Decimal("100")

MONTH_DESC = "统计月份，yyyy-MM，缺省为当月"


def cents_to_yuan(cents) -> float:
    return float((Decimal(cents or 0) / HUNDRED).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP))


@reports_router.get("/overview")
def overview(month: Optional[str] = Query(None, description=MONTH_DESC),
             department_id: Optional[int] = Query(None, description="部门 id，可选；不传则统计所有部门"),
             db: Session = Depends(get_db)):
    month = period.resolve_month(month)

    headcount, department_count, salary_cents, anomaly_employees = reports_dao.overview(db, month, department_id)

    return {"code": 200,
            "message": "操作成功",
            "data": {"month": month,
                     "department_id": department_id,
                     "department_name": ("全部部门" if department_id is None
                                         else reports_dao.department_name(db, department_id)),
                     "headcount": headcount,
                     "department_count": department_count,
                     "salary_total": cents_to_yuan(salary_cents),
                     "anomaly_employees": anomaly_employees
                     }
            }


@reports_router.get("/department-headcount")
def department_headcount(
        month: Optional[str] = Query(None, description="统计月份 yyyy-MM；不传按当前在职统计"),
        department_id: Optional[int] = Query(None, description="部门 id，可选；不传则统计所有部门"),
        db: Session = Depends(get_db)):

    if month is not None:
        month = period.check_month(month)

    items = reports_dao.department_headcount(db, month, department_id)
    return {"code": 200,
            "message": "操作成功",
            "data": {"month": month,
                     "department_id": department_id,
                     "department_name": ("全部部门" if department_id is None
                                         else reports_dao.department_name(db, department_id)),
                     "items": items,
                     "total": len(items)
                     }
            }


@reports_router.get("/salary-by-department")
def salary_by_department(month: Optional[str] = Query(None, description=MONTH_DESC),
                         department_id: Optional[int] = Query(None, description="部门 id，可选；不传则统计所有部门"),
                         db: Session = Depends(get_db)):
    month = period.resolve_month(month)

    rows = reports_dao.salary_by_department(db, month, department_id)
    items = []
    for r in rows:
        headcount = r["headcount"]
        total_cents = r["total_cents"]
        items.append({"department_id": r["department_id"],
                      "name": r["name"],
                      "department_name": r["name"],
                      "total_amount": cents_to_yuan(total_cents),
                      "avg_amount": cents_to_yuan(round(total_cents / headcount)) if headcount else 0.0,
                      "headcount": headcount
                      }
                     )

    return {"code": 200,
            "message": "操作成功",
            "data": {"month": month,
                     "department_id": department_id,
                     "department_name": ("全部部门" if department_id is None
                                         else reports_dao.department_name(db, department_id)),
                     "items": items,
                     "total_amount": cents_to_yuan(sum(r["total_cents"] for r in rows))}
            }


@reports_router.get("/attendance-anomalies")
def attendance_anomalies(department_id: Optional[int] = Query(None),
                         month: Optional[str] = Query(None, description=MONTH_DESC),
                         page: int = 1,
                         page_size: int = 20,
                         db: Session = Depends(get_db)
                         ):
    month = period.resolve_month(month)
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")

    rows, record_count, employee_count = reports_dao.attendance_anomalies(db,
                                                                          department_id,
                                                                          month,
                                                                          page,
                                                                          page_size
                                                                          )

    items = [{"id": row.AttendanceRecords.recode_id,
              "employee_no": row.AttendanceRecords.emp_code,
              "name": row.emp_name,
              "department_id": row.AttendanceRecords.dept_id,
              "department_name": row.dept_name,
              "date": row.AttendanceRecords.record_date.isoformat(),
              "status": row.AttendanceRecords.record_statu
              } for row in rows
             ]

    return {"code": 200,
            "message": "操作成功",
            "data": {"month": month,
                     "department_id": department_id,
                     "department_name": ("全部部门" if department_id is None
                                         else reports_dao.department_name(db, department_id)),
                     "items": items,
                     "record_count": record_count,
                     "employee_count": employee_count,
                     "total": record_count,
                     "page": page,
                     "page_size": page_size
                     }
            }


@reports_router.get("/attendance-monthly")
def attendance_monthly(department_id: Optional[int] = Query(None),
                       month: Optional[str] = Query(None, description=MONTH_DESC),
                       db: Session = Depends(get_db)
                       ):
    month = period.resolve_month(month)

    rows = reports_dao.attendance_monthly(db, department_id, month)

    by_dept = {}
    for row in rows:
        summary = by_dept.setdefault(row.dept_id, {"department_id": row.dept_id,
                                                   "department_name": row.dept_name,
                                                   "counts": {status: 0 for status in reports_dao.VALID_STATUS}
                                                   }
                                     )
        if row.status in summary["counts"]:
            summary["counts"][row.status] = int(row.count)

    items = []
    totals = {status: 0 for status in reports_dao.VALID_STATUS}
    for summary in by_dept.values():
        counts = summary["counts"]
        total_records = sum(counts.values())
        anomaly_count = counts["迟到"] + counts["缺勤"]
        items.append({"department_id": summary["department_id"],
                      "department_name": summary["department_name"],
                      "total_records": total_records,
                      "normal": counts["正常"],
                      "late": counts["迟到"],
                      "absent": counts["缺勤"],
                      "anomaly_count": anomaly_count,
                      "anomaly_rate": round(anomaly_count / total_records, 4) if total_records else 0.0
                      }
                     )
        for status in totals:
            totals[status] += counts[status]

    total_records = sum(totals.values())
    anomaly_count = totals["迟到"] + totals["缺勤"]

    return {"code": 200,
            "message": "操作成功",
            "data": {"month": month,
                     "department_id": department_id,
                     "department_name": ("全部部门" if department_id is None else reports_dao.department_name(db, department_id)),
                     "total_records": total_records,
                     "normal": totals["正常"],
                     "late": totals["迟到"],
                     "absent": totals["缺勤"],
                     "anomaly_count": anomaly_count,
                     "anomaly_rate": round(anomaly_count / total_records, 4) if total_records else 0.0,
                     "items": items
                     }
            }


@reports_router.get("/resigned-summary")
def resigned_summary(month: Optional[str] = Query(None, description="离职月份 yyyy-MM；不传查全部离职人员"),
                     role_id: Optional[int] = Query(None, description="角色 id，可选；不传查所有角色"),
                     department_id: Optional[int] = Query(None, description="部门 id，可选；不传查所有部门"),
                     db: Session = Depends(get_db)):
    """离职人员数量，按角色和部门汇总。"""
    month = period.check_month(month) if month is not None else None

    data = reports_dao.resigned_summary(db, month, role_id, department_id)
    data.update({"month": month, "role_id": role_id, "department_id": department_id})
    return {"code": 200,
            "message": "操作成功",
            "data": data
            }


@reports_router.get("/resigned-list")
def resigned_list(month: Optional[str] = Query(None, description="离职月份 yyyy-MM；不传查全部离职人员"),
                  role_id: Optional[int] = Query(None, description="角色 id，可选；不传查所有角色"),
                  department_id: Optional[int] = Query(None, description="部门 id，可选；不传查所有部门"),
                  page: int = 1,
                  page_size: int = 20,
                  db: Session = Depends(get_db)):
    """离职人员清单，含离职时的在职年限。"""
    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")

    month = period.check_month(month) if month is not None else None

    items, total = reports_dao.resigned_list(db, month, role_id, department_id, page, page_size)
    return {"code": 200,
            "message": "操作成功",
            "data": {"month": month,
                     "role_id": role_id,
                     "department_id": department_id,
                     "items": items,
                     "total": total,
                     "page": page,
                     "page_size": page_size
                     }
            }
