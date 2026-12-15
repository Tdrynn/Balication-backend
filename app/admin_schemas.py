from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator, model_validator
from app.services.admin_rules import SLUG, valid_maps_url

Kind = Literal["Destination", "Activity", "Accommodation"]
Unit = Literal["person", "night"]

class _Dest(BaseModel):
    @field_validator("mapsUrl", check_fields=False)
    @classmethod
    def _maps(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not valid_maps_url(v):
            raise ValueError("harus tautan https Google Maps")
        return v or None

    @model_validator(mode="after")
    def _pair(self):
        if (getattr(self, "latitude", None) is None) != (getattr(self, "longitude", None) is None):
            raise ValueError("latitude dan longitude harus diisi keduanya atau dikosongkan keduanya")
        return self

class DestinationCreate(_Dest):
    id: str | None = Field(default=None, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    kind: Kind = "Destination"
    category: str = Field(default="Destination", max_length=120)
    area: str = Field(default="", max_length=160)
    regencyId: str
    price: int = Field(default=0, ge=0, le=1_000_000_000)
    priceUnit: Unit = "person"
    hours: str = Field(default="-", max_length=120)
    description: str = Field(default="", max_length=5000)
    descriptionId: str | None = Field(default=None, max_length=5000)
    rating: float = Field(default=0, ge=0, le=5)
    reviews: int = Field(default=0, ge=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    mapsUrl: str | None = None
    isPopular: bool = False
    isActive: bool = True
    tags: list[str] = Field(default_factory=list, max_length=30)
    images: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("id")
    @classmethod
    def _id(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if v and not SLUG.match(v):
            raise ValueError("hanya huruf kecil, angka, dan tanda hubung (contoh: seminyak-beach)")
        return v or None

class DestinationPatch(_Dest):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    kind: Kind | None = None
    category: str | None = Field(default=None, max_length=120)
    area: str | None = Field(default=None, max_length=160)
    regencyId: str | None = None
    price: int | None = Field(default=None, ge=0, le=1_000_000_000)
    priceUnit: Unit | None = None
    hours: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    descriptionId: str | None = Field(default=None, max_length=5000)
    rating: float | None = Field(default=None, ge=0, le=5)
    reviews: int | None = Field(default=None, ge=0)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    mapsUrl: str | None = None
    isPopular: bool | None = None
    isActive: bool | None = None
    tags: list[str] | None = Field(default=None, max_length=30)
    images: list[str] | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def _pair(self):
        return self

class ImportIn(BaseModel):
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=2000)

class ImagesIn(BaseModel):
    urls: list[str] = Field(max_length=30)

class RegencyIn(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=40)
    name: str = Field(min_length=1, max_length=80)
    label: str = Field(min_length=1, max_length=80)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)

class RegencyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    label: str | None = Field(default=None, min_length=1, max_length=80)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

class CategoryIn(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=40)
    labelEn: str = Field(min_length=1, max_length=60)
    labelId: str = Field(min_length=1, max_length=60)
    matchTerms: list[str] = Field(default_factory=list, max_length=30)
    sortOrder: int = 0

class CategoryPatch(BaseModel):
    labelEn: str | None = Field(default=None, min_length=1, max_length=60)
    labelId: str | None = Field(default=None, min_length=1, max_length=60)
    matchTerms: list[str] | None = Field(default=None, max_length=30)
    sortOrder: int | None = None

class UserPatch(BaseModel):
    role: Literal["user", "admin"] | None = None
    name: str | None = Field(default=None, min_length=1, max_length=40)

HEX = r"^#[0-9a-fA-F]{6}$"

def _https(v: str | None) -> str | None:
    v = (v or "").strip()
    if v and not v.startswith("https://"):
        raise ValueError("URL gambar harus diawali https://")
    return v or None

class NewsIn(BaseModel):
    textEn: str = Field(min_length=1, max_length=160)
    textId: str = Field(min_length=1, max_length=160)
    imageUrl: str | None = None
    gradientFrom: str = Field(default="#2A7F78", pattern=HEX)
    gradientTo: str = Field(default="#12423F", pattern=HEX)
    sortOrder: int = Field(default=0, ge=0, le=9999)
    isActive: bool = True

    @field_validator("textEn", "textId")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("tidak boleh kosong")
        return v

    @field_validator("imageUrl")
    @classmethod
    def _img(cls, v: str | None) -> str | None:
        return _https(v)

class NewsPatch(BaseModel):
    textEn: str | None = Field(default=None, min_length=1, max_length=160)
    textId: str | None = Field(default=None, min_length=1, max_length=160)
    imageUrl: str | None = None
    gradientFrom: str | None = Field(default=None, pattern=HEX)
    gradientTo: str | None = Field(default=None, pattern=HEX)
    sortOrder: int | None = Field(default=None, ge=0, le=9999)
    isActive: bool | None = None

    @field_validator("textEn", "textId")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("tidak boleh kosong")
        return v

    @field_validator("imageUrl")
    @classmethod
    def _img(cls, v: str | None) -> str | None:
        return _https(v)