from fastapi import HTTPException
from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from dao.employees_dao import period, soft_delete
from logger import get_logger
from model.employees_model import Employees
from model.roles_model import Roles

logger = get_logger(__name__)


def get_roles(db: Session, page: int = 1, page_size: int = 20,
              month: str = None, include_history: bool = False):
    """角色分页列表。

    - month 不传：当前有效角色，count_num 为当前在职人数；
      include_history=True 时连历史版本与已删除角色一起返回。
    - month 传：该月有效的角色，count_num 为该月在岗人数。
    """
    if month:
        emp_cond = and_(Employees.role_id == Roles.role_id,
                        period.employee_active_in_month(month))
    else:
        emp_cond = and_(Employees.role_id == Roles.role_id,
                        period.employee_current())

    query = (db.query(Roles.role_id,
                      Roles.role_name,
                      Roles.del_flag,
                      Roles.create_time,
                      Roles.delete_time,
                      func.count(Employees.emp_id).label("count_num"))
             .outerjoin(Employees, emp_cond)
             )

    if month:
        query = query.filter(period.record_active_in_month(Roles, month))
    elif not include_history:
        query = query.filter(soft_delete.current(Roles))

    query = (query
             .group_by(Roles.role_id, Roles.role_name, Roles.del_flag,
                       Roles.create_time, Roles.delete_time)
             .order_by(Roles.role_id)
             )

    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()

    items = [{"role_id": r.role_id,
              "role_name": r.role_name,
              "count_num": r.count_num,
              "del_flag": r.del_flag,
              "record_status": soft_delete.record_status(r),
              "is_history": r.del_flag == soft_delete.INACTIVE and r.delete_time is None,
              "is_deleted": r.del_flag == soft_delete.INACTIVE and r.delete_time is not None,
              "create_time": r.create_time.isoformat() if r.create_time else None,
              "delete_time": r.delete_time.isoformat() if r.delete_time else None,
              } for r in rows
             ]
    return items, total


def get_role(db: Session, role_name: str, exclude_id: int = None):
    """按名称取未删除的当前角色（用于重名校验）。"""
    query = (db.query(Roles)
             .filter(Roles.role_name == role_name, soft_delete.current(Roles))
             )
    if exclude_id is not None:
        query = query.filter(Roles.role_id != exclude_id)
    return query.first()


def create_role(db: Session, role_name: str):
    role = Roles(role_name=role_name, del_flag=soft_delete.CURRENT)
    try:
        db.add(role)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("新增角色失败：role_name=%s", role_name)
        raise
    db.refresh(role)
    logger.info("新增角色成功：role_id=%s role_name=%s", role.role_id, role.role_name)
    return role


def get_role_by_id(db: Session, role_id: int, month: str = None):
    """角色详情；传 month 时取该月有效的角色，count_num 按该月在岗人数。"""
    if month:
        emp_cond = and_(Employees.role_id == Roles.role_id,
                        period.employee_active_in_month(month))
    else:
        emp_cond = and_(Employees.role_id == Roles.role_id,
                        period.employee_current())

    query = (db.query(Roles.role_id,
                      Roles.role_name,
                      Roles.del_flag,
                      Roles.create_time,
                      Roles.delete_time,
                      func.count(Employees.emp_id).label("count_num"))
             .outerjoin(Employees, emp_cond)
             .filter(Roles.role_id == role_id)
             )
    if month:
        query = query.filter(period.record_active_in_month(Roles, month))
    else:
        query = query.filter(soft_delete.current(Roles))

    return (query
            .group_by(Roles.role_id, Roles.role_name, Roles.del_flag,
                      Roles.create_time, Roles.delete_time)
            .first()
            )


def update_role_by_id(db: Session, role_id: int, role_name: str):
    """软更新角色名称：先把旧名称存档成历史版本，再原地更新当前行（role_id 不变）。"""
    role = (db.query(Roles)
            .filter(Roles.role_id == role_id, soft_delete.current(Roles))
            .first())
    if role is None:
        return None

    # 数据库已去掉唯一约束，改名时在未删除范围内查重（排除自己）
    if get_role(db, role_name, exclude_id=role_id):
        raise HTTPException(status_code=409, detail="名称与现有角色重复")

    if role.role_name == role_name:
        return role

    old_name = role.role_name
    soft_delete.archive(db, role)
    role.role_name = role_name
    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("更新角色失败：role_id=%s role_name=%s", role_id, role_name)
        raise
    db.refresh(role)
    logger.info("更新角色成功：role_id=%s %s -> %s", role_id, old_name, role_name)
    return role


def delete_role_by_id(db: Session, role_id: int):
    """软删除角色：del_flag='Y' + delete_time，历史数据保留。"""
    role = (db.query(Roles)
            .filter(Roles.role_id == role_id, soft_delete.current(Roles))
            .first())
    if role is None:
        return None

    emp = (db.query(Employees)
           .filter(Employees.role_id == role_id, period.employee_current())
           .first())
    if emp:
        raise HTTPException(status_code=409, detail="该角色仍有员工使用，无法删除")

    try:
        soft_delete.mark_deleted(role)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("删除角色失败：role_id=%s", role_id)
        raise
    db.refresh(role)
    logger.info("软删除角色成功：role_id=%s role_name=%s delete_time=%s",
                role.role_id, role.role_name, role.delete_time)
    return role
