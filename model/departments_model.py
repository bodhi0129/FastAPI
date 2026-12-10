from sqlalchemy import Column, DateTime, Integer, String, text
from database import Base


class Departments(Base):
    __tablename__ = 'departments'

    dept_id = Column(Integer, primary_key=True, autoincrement=True, comment="部门ID")
    dept_name = Column(String(100), nullable=False, comment="部门名称")
    create_time = Column(DateTime, nullable=False,
                         server_default=text('CURRENT_TIMESTAMP'),
                         comment="创建时间")
    delete_time = Column(DateTime, nullable=True, default=None, comment="删除时间，空表示未删除")
