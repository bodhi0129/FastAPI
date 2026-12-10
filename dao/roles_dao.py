from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from model.employees_model import Employees
from model.roles_model import Roles


def get_roles(db, page: int = 1, page_size: int = 20):
    query = (db.query(Roles.role_id, Roles.role_name, func.count(Employees.emp_id).label("count_num"))
             .outerjoin(Employees, Employees.role_id == Roles.role_id)
             .group_by(Roles.role_id, Roles.role_name)
             .order_by(Roles.role_id)
            )

    total = query.count()

    offset = (page - 1) * page_size
    rows = query.offset(offset).limit(page_size).all()

    items = [i._asdict() for i in rows]
    return items, total


def get_role(db, role_name: str):
    return db.query(Roles).filter(Roles.role_name == role_name).first()


def create_role(db, role_name: str):
    role = Roles(role_name=role_name)
    try:
        db.add(role)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="名称已存在") from None
    except Exception:
        db.rollback()
        raise
    db.refresh(role)
    return role


def get_role_by_id(db, role_id: int):
    row = (db.query(Roles.role_id,
                    Roles.role_name,
                    Roles.create_time,
                    func.count(Employees.emp_id).label("count_num"))
           .outerjoin(Employees, Employees.role_id == Roles.role_id)
           .filter(Roles.role_id == role_id)
           .group_by(Roles.role_id, Roles.role_name,Roles.create_time)
           .first()
           )
    return row

def update_role_by_id(db, role_id: int, role_name: str):
    role = db.query(Roles).filter(Roles.role_id == role_id).first()
    if role is None:
        return None
    role.role_name = role_name
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="名称与现有角色重复")
    db.refresh(role)
    return role


def delete_role_by_id(db, role_id: int):
    role = db.query(Roles).filter(Roles.role_id == role_id).first()
    if role is None:
        return None

    emp = db.query(Employees).filter(Employees.role_id == role_id).first()
    if emp:
        raise HTTPException(status_code=409, detail="该角色仍有员工使用，无法删除")

    try:
        db.delete(role)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="该角色仍有员工使用，无法删除")
    except Exception:
        db.rollback()
        raise
    return role
