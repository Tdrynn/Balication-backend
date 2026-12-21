from typing import Literal
from pydantic import BaseModel, EmailStr, Field, field_validator
import re

AVATAR_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("nama tidak boleh kosong")
        return v

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)

class RefreshIn(BaseModel):
    refreshToken: str = Field(min_length=10)

class ProfilePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    avatar: str | None = None

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("nama tidak boleh kosong")
        return v

    @field_validator("avatar")
    @classmethod
    def _avatar(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip().lower()
            if v and not AVATAR_ID.match(v):
                raise ValueError("id avatar tidak valid (huruf kecil, angka, - atau _, maks. 32)")
        return v

class PreferencesIn(BaseModel):
    categories: list[str] = Field(min_length=3, max_length=20)

class StopIn(BaseModel):
    destinationId: str
    startMinutes: int = Field(ge=0, le=2879)
    durationMinutes: int = Field(ge=1, le=1440)
    travelMinutes: int | None = Field(default=None, ge=0, le=1440)
    travelKm: float | None = Field(default=None, ge=0, le=2000)

class DayIn(BaseModel):
    title: str = Field(default="", max_length=120)
    stops: list[StopIn] = Field(max_length=20)
    stayDestinationId: str | None = None
    departMinutes: int | None = Field(default=None, ge=0, le=1439)
    returnMinutes: int | None = Field(default=None, ge=0, le=1439)
    returnTravelMinutes: int | None = Field(default=None, ge=0, le=1440)

class ItineraryIn(BaseModel):
    travelers: int = Field(ge=1, le=50)
    totalCost: int = Field(ge=0)
    totalHours: int = Field(ge=0)
    stayDestinationId: str | None = None
    vehicleId: str = Field(default="car", pattern=r"^[a-z]{2,16}$")
    days: list[DayIn] = Field(min_length=1, max_length=21)

class AddDaysIn(BaseModel):
    """Tambah hari ke itinerary yang sudah ada; hari lama tidak disentuh."""
    totalCost: int = Field(ge=0)
    totalHours: int = Field(ge=0)
    days: list[DayIn] = Field(min_length=1, max_length=14)


class SaveNameIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class GenerateIn(BaseModel):
    categories: list[str] = Field(default_factory=list, max_length=20)
    regencyIds: list[str] = Field(default_factory=list, max_length=20)
    budgetMaxPerPerson: int | None = Field(default=None, ge=0)
    days: int = Field(ge=1, le=14)
    travelers: int = Field(ge=1, le=50)
    selectedIds: list[str] = Field(default_factory=list, max_length=60)

class HistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)

class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=500)
    language: Literal["id", "en"] = "id"
    history: list[HistoryItem] = Field(default_factory=list, max_length=30)

    @field_validator("message")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("pesan kosong")
        return v
    
class ForgotIn(BaseModel):
    email: EmailStr

class ResetPasswordIn(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6,8}$")
    newPassword: str = Field(min_length=6, max_length=72)

class ChangePasswordIn(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=72)
    newPassword: str = Field(min_length=6, max_length=72)
    
class ForgotIn(BaseModel):
    email: EmailStr

class VerifyCodeIn(BaseModel):
    email: EmailStr
    code: str = Field(pattern=r"^\d{6}$")

class ResetPasswordIn(BaseModel):
    resetToken: str = Field(min_length=20, max_length=600)
    newPassword: str = Field(min_length=6, max_length=72)

class ChangePasswordIn(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=72)
    newPassword: str = Field(min_length=6, max_length=72)