from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func

import models
import schemas
from database import engine, get_db

app = FastAPI(
    title="Real-Time Vehicle Analytics API",
    description="Vehicle Detection and Traffic Analytics",
    version="1.0.0"
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/")
def home():
    return {
        "message": "Vehicle Analytics API is running",
        "status": "success"
    }


@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/events", response_model=schemas.VehicleEventResponse)
def create_event(
    event: schemas.VehicleEventCreate,
    db: Session = Depends(get_db)
):
    try:
        new_event = models.VehicleEvent(**event.model_dump())
        db.add(new_event)
        db.commit()
        db.refresh(new_event)
        return new_event
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not store vehicle event")


@app.get("/events", response_model=list[schemas.VehicleEventResponse])
def get_events(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db)
):
    return (
        db.query(models.VehicleEvent)
        .order_by(models.VehicleEvent.detected_at.desc())
        .limit(limit)
        .all()
    )


@app.get("/analytics/counts")
def get_counts(db: Session = Depends(get_db)):
    total = db.query(func.count(models.VehicleEvent.id)).scalar() or 0

    incoming = (
        db.query(func.count(models.VehicleEvent.id))
        .filter(models.VehicleEvent.direction == "IN")
        .scalar() or 0
    )

    outgoing = (
        db.query(func.count(models.VehicleEvent.id))
        .filter(models.VehicleEvent.direction == "OUT")
        .scalar() or 0
    )

    return {
        "total_vehicles": total,
        "IN": incoming,
        "OUT": outgoing
    }


@app.get("/analytics/colors")
def get_color_analytics(db: Session = Depends(get_db)):
    results = (
        db.query(
            models.VehicleEvent.color,
            func.count(models.VehicleEvent.id).label("count")
        )
        .group_by(models.VehicleEvent.color)
        .all()
    )

    return {
        "color_analytics": [
            {"color": color or "Unknown", "count": count}
            for color, count in results
        ]
    }


@app.get("/events/recent")
def get_recent_events(
    limit: int = 10,
    db: Session = Depends(get_db)
):
    if limit < 1 or limit > 100:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 100"
        )

    return (
        db.query(models.VehicleEvent)
        .order_by(models.VehicleEvent.detected_at.desc())
        .limit(limit)
        .all()
    )
