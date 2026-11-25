from sqlalchemy import Column, BigInteger, String, DateTime, func
from database import Base


class VehicleEvent(Base):
    __tablename__ = "vehicle_events"

    id = Column(BigInteger, primary_key=True, index=True)
    vehicle_id = Column(String(100), nullable=False)
    vehicle_type = Column(String(50), nullable=True)
    color = Column(String(30), nullable=True)
    detected_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
    direction = Column(String(10), nullable=False)