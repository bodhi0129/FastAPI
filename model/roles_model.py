from sqlalchemy import Column, DateTime, Integer, String, text
from database import Base


class Roles(Base):

    __tablename__ = "roles"

    role_id = Column(Integer, primary_key=True, autoincrement=True)
    role_name = Column(String(50), nullable=False, comment="角色名称")
    del_flag = Column(String(5), nullable=False, default="N", server_default="N",
                      comment="删除/失效标记：N 当前有效；Y 非当前（历史版本/已删除）")
    create_time = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
                         comment="创建时间")
    delete_time = Column(DateTime, nullable=True, default=None, comment="删除时间，空表示未删除")
