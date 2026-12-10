from decimal import Decimal
from pydantic import BaseModel, Field

class SalCreate(BaseModel):
    emp_code: str = Field(max_length=32)
    month: str = Field(max_length=7, description='月份格式:yyyy-MM')
    amount: Decimal

class SalUpdate(BaseModel):
    amount: Decimal