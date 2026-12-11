from sqlalchemy import Column, DateTime, Integer, String, text
from database import Base


class Employees(Base):
    __tablename__ = "employees"

    emp_id = Column(Integer, primary_key=True, autoincrement=True)
    emp_code = Column(String(50), nullable=False)
    emp_name = Column(String(50), nullable=False)
    job = Column(String(50), nullable=False)
    dept_id = Column(Integer, nullable=True)
    role_id = Column(Integer, nullable=True)
    emp_status = Column(String(10), nullable=False, default="在职", server_default="在职",
                        comment="是否在职：在职/离职，默认在职")
    del_flag = Column(String(5), nullable=False, default="N", server_default="N",
                      comment="删除/失效标记：N 当前有效；Y 非当前（调岗历史版本/离职）")
    create_time = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
                         comment="建档时间，月度报表据此判断当月是否在职")
    delete_time = Column(DateTime, nullable=True, default=None,
                         comment="失效时间（离职时间），NULL 表示未失效（调岗历史版本为 NULL）")
