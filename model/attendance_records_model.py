from sqlalchemy import Column, Date, Integer, String, UniqueConstraint
from database import Base

class AttendanceRecords(Base):
    __tablename__ = 'attendance_records'
    __table_args__ = (
        UniqueConstraint('emp_code', 'record_date', name='uk_att_emp_date'),
    )
    recode_id = Column(Integer, primary_key=True, autoincrement=True)
    emp_code = Column(String(50), nullable=False)
    dept_id = Column(Integer, nullable=False)
    record_date = Column(Date, nullable=False)
    record_statu = Column(String(50), nullable=False)
