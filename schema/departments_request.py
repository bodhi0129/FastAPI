from pydantic import BaseModel

class DeptCreate(BaseModel):
    name: str

class DeptUpdate(BaseModel):
    name: str