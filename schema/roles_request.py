from pydantic import BaseModel

class RolesCreate(BaseModel):
    name: str

class RolesUpdate(BaseModel):
    name: str