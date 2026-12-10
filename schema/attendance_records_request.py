from datetime import date as date_type
from pydantic import BaseModel, Field

class AttendanceCreate(BaseModel):
    emp_code: str = Field(..., min_length=1)
    date: date_type
    status: str = Field(..., min_length=1)


class AttendanceUpdate(BaseModel):
    status: str = Field(..., min_length=1)
