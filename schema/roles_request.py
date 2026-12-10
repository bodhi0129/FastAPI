from pydantic import BaseModel, Field

class RolesCreate(BaseModel):
    name: str

class RolesUpdate(BaseModel):
    name: str