from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class VehicleEventCreate(BaseModel):
    vehicle_id: str = Field(min_length=1, max_length=100)
    vehicle_type: Optional[str] = None
    color: Optional[str] = None
    direction: str = Field(default="IN", pattern="^(IN|OUT)$")


class VehicleEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: str
    vehicle_type: Optional[str]
    color: Optional[str]
    detected_at: datetime
    direction: str