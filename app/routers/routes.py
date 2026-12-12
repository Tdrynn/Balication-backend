"""POST /routes/legs: jarak dan waktu mengemudi antar titik (OSRM). Perlu login."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.errors import ApiError
from app.security import CurrentUser, current_user
from app.services.routing import MAX_POINTS, road_legs

router = APIRouter(tags=["routes"])


class PointIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class LegsIn(BaseModel):
    points: list[PointIn] = Field(min_length=2, max_length=MAX_POINTS)


@router.post("/routes/legs")
def legs(body: LegsIn, user: CurrentUser = Depends(current_user)):
    result = road_legs([(p.lat, p.lng) for p in body.points])
    if result is None:
        # Aplikasi menangkap ini dan memakai perkiraan garis lurus
        raise ApiError(502, "ROUTING_UNAVAILABLE", "Layanan rute sedang tidak tersedia.")
    return {"legs": result, "source": "osrm"}