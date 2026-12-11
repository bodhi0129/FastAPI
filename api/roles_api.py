from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from dao.employees_dao import period
from dao.roles_dao import create_role, get_role, get_roles, get_role_by_id, update_role_by_id, delete_role_by_id
from database import get_db
from schema.roles_request import RolesCreate,RolesUpdate

roles_router = APIRouter()


@roles_router.get("")
def get_roles_api(page: int = Query(1, ge=1),
                  page_size: int = Query(20, ge=1, le=100),
                  month: Optional[str] = Query(None, description="月份 yyyy-MM；不传查当前有效角色"),
                  include_history: bool = Query(False, description="是否包含历史版本与已删除数据（不传月份时有效）"),
                  db: Session = Depends(get_db)
                  ):
    month = period.check_month(month) if month is not None else None
    if month:
        include_history = False

    items, total = get_roles(db, page, page_size, month, include_history)
    return {"code": 200,
            "message": "操作成功",
            "data": {"items": items, "total": total,
                     "month": month, "page": page, "page_size": page_size}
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
def get_role_by_id_api(id: int,
                       month: Optional[str] = Query(None, description="月份 yyyy-MM；传月份时取该月有效的角色"),
                       db: Session = Depends(get_db)):
    month = period.check_month(month) if month is not None else None
    role = get_role_by_id(db, id, month)
    if role is None:
        raise HTTPException(status_code=404, detail="角色不存在或该月份无效")
    return {"code": 200,
            "message": "操作成功",
            "data": {"id": role.role_id,
                     "name": role.role_name,
                     "count_num": role.count_num,
                     "del_flag": role.del_flag,
                     "month": month,
                     "create_time": role.create_time.isoformat() if role.create_time else None,
                     "delete_time": role.delete_time.isoformat() if role.delete_time else None,
                     }
            }

@roles_router.patch("/{id}")
def update_role_by_id_api(id: int, role_update: RolesUpdate, db: Session = Depends(get_db)):
    """软更新角色名称：旧名称存档为历史版本，role_id 保持不变。"""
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
    """软删除角色：del_flag='Y' + delete_time，不物理删除，历史数据保留。"""
    role = delete_role_by_id(db, id)
    if role is None:
        raise HTTPException(status_code=404, detail="角色不存在")
    return {"code": 200,
            "message": "删除成功",
            "data": {"deleted": True,
                     "id": role.role_id,
                     "del_flag": role.del_flag,
                     "delete_time": role.delete_time.isoformat() if role.delete_time else None,
                     }
            }
