from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, text
from database import Base

class Employees(Base):
    __tablename__ = "employees"

    emp_id = Column(Integer, primary_key=True, autoincrement=True)
    emp_code = Column(String(50), unique=True, nullable=False)
    emp_name = Column(String(50), nullable=False)
    job = Column(String(50), nullable=False)
    dept_id = Column(Integer, ForeignKey("departments.dept_id"), index=True)
    role_id = Column(Integer, ForeignKey("roles.role_id"), index=True)
    del_flag = Column(String(5), nullable=False, default="Y", server_default="Y",
                      comment="在职标记：Y 在职，N 离职")
    create_time = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"),
                         comment="建档时间，月度报表据此判断当月是否在职")
    delete_time = Column(DateTime, nullable=True, default=None,
                         comment="离职时间，NULL 表示在职")
