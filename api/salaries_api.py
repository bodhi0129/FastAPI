from decimal import ROUND_HALF_UP, Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from dao import salaries_dao
from dao.employees_dao import period
from database import get_db
from schema import salaries_request

salaries_router = APIRouter()

HUNDRED = Decimal("100")


def yuan_to_cents(amount: Decimal) -> int:
    return int((Decimal(amount) * HUNDRED).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def cents_to_yuan(cents) -> float:
    return float((Decimal(cents or 0) / HUNDRED).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP))


def sal_to_dict(sal):
    return {"sal_id": sal.sal_id,
            "employee_code": sal.emp_code,
            "department_id": sal.dept_id,
            "month": sal.sal_month,
            "amount": cents_to_yuan(sal.amount)
            }


@salaries_router.post("")
def create_sal(data: salaries_request.SalCreate, db=Depends(get_db)):
    period.check_month(data.month)

    if data.amount < 0:
        raise HTTPException(status_code=422, detail="金额不能为负数")

    employee = salaries_dao.get_employee(db, data.emp_code)
    if employee is None:
        raise HTTPException(status_code=404, detail="员工不存在")

    try:
        sal = salaries_dao.create_sal(db,
                                      data.emp_code,
                                      employee.dept_id,
                                      data.month,
                                      yuan_to_cents(data.amount)
                                      )
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="该员工该月份已存在薪资记录") from None

    return {"code": 200,
            "message": "录入成功",
            "data": sal_to_dict(sal)
            }


@salaries_router.get("/summary")
def salaries_summary(month: Optional[str] = Query(None, description="月份 yyyy-MM，默认当月"),
                     department_id: Optional[int] = None,
                     db=Depends(get_db)):
    month = period.resolve_month(month)

    rows = salaries_dao.summary_by_department(db, month, department_id)
    items = [{"department_id": r.dept_id,
              "name": r.dept_name,
              "headcount": r.headcount,
              "total_amount": cents_to_yuan(r.total_cents)
              } for r in rows
             ]

    return {"code": 200,
            "message": "操作成功",
            "data": {"month": month,
                     "items": items,
                     "total_amount": cents_to_yuan(sum((r.total_cents or 0) for r in rows))
                     }
            }


@salaries_router.get("")
def list_salaries(emp_code: Optional[str] = None,
                  department_id: Optional[int] = None,
                  month: Optional[str] = Query(None, description="月份 yyyy-MM，默认当月"),
                  min_amount: Optional[Decimal] = None,
                  max_amount: Optional[Decimal] = None,
                  page: int = 1,
                  page_size: int = 20,
                  db=Depends(get_db)):

    if page < 1 or page_size < 1 or page_size > 100:
        raise HTTPException(status_code=422, detail="分页参数非法")
    month = period.resolve_month(month)
    if (min_amount is not None and min_amount < 0) or (max_amount is not None and max_amount < 0):
        raise HTTPException(status_code=422, detail="金额不能为负数")
    if min_amount is not None and max_amount is not None and min_amount > max_amount:
        raise HTTPException(status_code=422, detail="金额区间非法：下限大于上限")

    min_cents = yuan_to_cents(min_amount) if min_amount is not None else None
    max_cents = yuan_to_cents(max_amount) if max_amount is not None else None

    total, total_cents, rows = salaries_dao.query_salaries(db,
                                                           emp_code=emp_code,
                                                           department_id=department_id,
                                                           month=month,
                                                           min_cents=min_cents,
                                                           max_cents=max_cents,
                                                           page=page,
                                                           page_size=page_size
                                                           )

    items = [{"id": r.id,
              "employee_id": r.employee_id,
              "employee_no": r.emp_code,
              "name": r.emp_name,
              "department_id": r.dept_id,
              "department_name": r.dept_name,
              "month": r.sal_month,
              "amount": cents_to_yuan(r.amount_cents)
              } for r in rows
             ]

    return {"code": 200,
            "message": "操作成功",
            "data": {"items": items,
                     "month": month,
                     "total_amount": cents_to_yuan(total_cents),
                     "total": total,
                     "page": page,
                     "page_size": page_size
                     }
            }


@salaries_router.patch("/{emp_code}")
def correct_sal(emp_code: str, data: salaries_request.SalUpdate,
                month: Optional[str] = Query(None, description="月份 yyyy-MM，不传取最新一条记录"),
                db=Depends(get_db)):
    if data.amount < 0:
        raise HTTPException(status_code=422, detail="金额不能为负数")
    if month is not None:
        period.check_month(month)

    sal = salaries_dao.get_latest_sal(db, emp_code, month)
    if sal is None:
        raise HTTPException(status_code=404, detail="该员工的薪资记录不存在")

    salaries_dao.update_amount(db, sal, yuan_to_cents(data.amount))
    return {"code": 200, "message": "更正成功", "data": sal_to_dict(sal)}


@salaries_router.delete("/{emp_code}")
def delete_sal(emp_code: str, month: str = Query(..., description="月份 yyyy-MM"), db=Depends(get_db)):
    period.check_month(month)

    sals = salaries_dao.get_sals_by_emp_month(db, emp_code, month)
    if not sals:
        raise HTTPException(status_code=404, detail="该员工该月份没有薪资记录")
    if len(sals) < 2:
        raise HTTPException(status_code=409, detail="该员工该月份只有一条记录，不满足删除条件")

    target = sals[0]
    deleted = sal_to_dict(target)
    salaries_dao.delete_sal(db, target)
    return {"code": 200,
            "message": "删除成功",
            "data": deleted
            }
