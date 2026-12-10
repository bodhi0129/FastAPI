from typing import Optional
from pydantic import BaseModel, Field


class EmployeeCreate(BaseModel):
    employee_no: str = Field(..., min_length=1, max_length=20)
    name: str = Field(..., min_length=1, max_length=50)
    position: Optional[str] = Field(default='', max_length=50)
    department_id: int = Field(...)
    role_id: int = Field(...)
    emp_status: Optional[str] = Field(default="Y", max_length=1,
                                      description="在职状态：Y 在职，N 离职，默认 Y")


class EmployeeUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=50)
    position: Optional[str] = Field(default=None, max_length=50)
    department_id: Optional[int] = Field(default=None)
    role_id: Optional[int] = Field(default=None)
    emp_status: Optional[str] = Field(default=None, max_length=1,
                                      description="在职状态：Y 在职，N 离职")
