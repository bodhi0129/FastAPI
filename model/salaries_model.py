from sqlalchemy import Column, Integer, String, ForeignKey
from database import Base

class Salaries(Base):
    __tablename__ = 'salaries'
    sal_id = Column(Integer, primary_key=True, autoincrement=True)
    emp_code = Column(String(50), ForeignKey('employees.emp_code'), nullable=False)
    dept_id = Column(Integer, nullable=False)
    sal_month = Column(String(7), nullable=False)
    amount = Column(Integer, nullable=False)
