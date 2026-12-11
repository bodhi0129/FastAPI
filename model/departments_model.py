from sqlalchemy import Column, DateTime, Index, Integer, String, text
from database import Base


class Departments(Base):
    __tablename__ = "departments"
    __table_args__ = (
        Index("idx_departments_name", "dept_name"),
        Index("idx_departments_del_flag", "del_flag"),
    )

    dept_id = Column(Integer, primary_key=True, autoincrement=True)
    dept_name = Column(String(100), nullable=False)
    del_flag = Column(String(5), nullable=False, default="N", server_default="N")
    create_time = Column(DateTime, nullable=False,
                         server_default=text("CURRENT_TIMESTAMP"))
    delete_time = Column(DateTime, nullable=True, default=None)
