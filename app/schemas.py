"""Bentuk body permintaan. Nama field memakai camelCase agar sama dengan JSON di aplikasi."""
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

import re

# Id avatar bawaan aplikasi (AVATAR_PRESETS di src/components/profile/avatar.tsx).
# Cukup berbentuk id sederhana, jadi menambah gambar baru di aplikasi TIDAK perlu mengubah backend.
# '' = kembali memakai huruf pertama nama.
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


class DayIn(BaseModel):
    title: str = Field(default="", max_length=120)
    stops: list[StopIn] = Field(max_length=20)


class ItineraryIn(BaseModel):
    travelers: int = Field(ge=1, le=50)
    totalCost: int = Field(ge=0)
    totalHours: int = Field(ge=0)
    stayDestinationId: str | None = None
    vehicleId: str = Field(default="car", pattern=r"^[a-z]{2,16}$")  # car | motor | taxi (aplikasi yang menentukan artinya)
    days: list[DayIn] = Field(min_length=1, max_length=14)


class GenerateIn(BaseModel):
    categories: list[str] = Field(default_factory=list, max_length=20)
    regencyIds: list[str] = Field(default_factory=list, max_length=20)
    budgetMaxPerPerson: int | None = Field(default=None, ge=0)  # None = tanpa batas
    days: int = Field(ge=1, le=14)
    travelers: int = Field(ge=1, le=50)
    selectedIds: list[str] = Field(default_factory=list, max_length=60)  # kosong = dipilihkan otomatis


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