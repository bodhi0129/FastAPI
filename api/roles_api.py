from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from dao.roles_dao import create_role,get_role,get_roles,get_role_by_id,update_role_by_id,delete_role_by_id
from database import get_db
from schema.roles_request import RolesCreate,RolesUpdate

roles_router = APIRouter()


@roles_router.get("")
def get_roles_api(page: int = Query(1, ge=1),
                  page_size: int = Query(20, ge=1, le=100),
                  db: Session = Depends(get_db)
                  ):
    items, total = get_roles(db, page, page_size)
    return {"code": 200,
            "message": "操作成功",
            "data": {"items": items, "total": total, "page": page, "page_size": page_size}
            }


@roles_router.post("")
def add_role_api(role_create: RolesCreate, db: Session = Depends(get_db)):
    name = role_create.name.strip()
    if not name or len(name) > 20:
        raise HTTPException(status_code=422, detail="名称为空或超长")

    if get_role(db, name):
        raise HTTPException(status_code=409, detail="名称已存在")

    role = create_role(db, name)
    return {"code": 200,
            "message": "操作成功",
            "data": {"id": role.role_id, "name": role.role_name}
            }

@roles_router.get("/{id}")
def get_role_by_id_api(id: int, db: Session = Depends(get_db)):
    role = get_role_by_id(db, id)
    if role is None:
        raise HTTPException(status_code=404, detail="角色不存在")
    return {"code": 200,
            "message": "操作成功",
            "data": {"id": role.role_id,
                     "name": role.role_name,
                     "count_num": role.count_num,
                     "create_time": role.create_time}
            }

@roles_router.patch("/{id}")
def update_role_by_id_api(id: int, role_update: RolesUpdate, db: Session = Depends(get_db)):
    name = role_update.name.strip()
    if not name or len(name) > 20:
        raise HTTPException(status_code=422, detail="名称为空或超长")
    role = update_role_by_id(db, id, name)
    if role is None:
        raise HTTPException(status_code=404, detail="角色不存在")
    return {"code": 200,
            "message": "操作成功",
            "data": {"id": role.role_id, "name": role.role_name}
            }

@roles_router.delete("/{id}")
def delete_role_by_id_api(id: int, db: Session = Depends(get_db)):
    role = delete_role_by_id(db, id)
    if role is None:
        raise HTTPException(status_code=404, detail="角色不存在")
    return {"code": 200,
            "message": "删除成功",
            "data": {"deleted": True}
            }