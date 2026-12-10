from sqlalchemy import Column, Integer, String, DateTime,func
from database import Base

class Roles(Base):
    __tablename__ = "roles"
    role_id = Column(Integer, primary_key=True, autoincrement=True)
    role_name = Column(String(50), unique=True, nullable=False)
    create_time = Column(DateTime,server_default=func.now())
