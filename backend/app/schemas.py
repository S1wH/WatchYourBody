"""Pydantic request/response models for the public API."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class SegmentValue(BaseModel):
    kg: float | None = None
    percent: float | None = None


class Segments(BaseModel):
    muscle: dict[str, SegmentValue] = Field(default_factory=dict)
    fat: dict[str, SegmentValue] = Field(default_factory=dict)


class MeasurementOut(BaseModel):
    id: int
    measured_at: date
    weight_kg: float
    muscle_mass_kg: float
    body_fat_pct: float
    body_fat_kg: float | None = None
    water_kg: float | None = None
    protein_kg: float | None = None
    bone_kg: float | None = None
    visceral_fat: float | None = None
    bmi: float | None = None
    lean_mass_kg: float | None = None
    bmr_kcal: float | None = None
    daily_calories_kcal: float | None = None
    ideal_weight_kg: float | None = None
    inbody_score: int | None = None
    height_cm: float | None = None
    age: int | None = None
    segments: Segments | None = None
    source_filename: str | None = None
    created_at: datetime | None = None


class UserOut(BaseModel):
    id: int
    email: str | None
    display_name: str
    avatar_url: str | None
    friend_code: str
    has_password: bool


class RegisterIn(BaseModel):
    email: str
    password: str
    display_name: str | None = None
    invite_code: str | None = None


class LoginIn(BaseModel):
    email: str
    password: str


class AuthProvidersOut(BaseModel):
    email: bool = True
    google: bool
    vk: bool
    invite_required: bool = False


class FriendUserOut(BaseModel):
    id: int
    display_name: str
    avatar_url: str | None = None


class FriendMainMetrics(BaseModel):
    measured_at: date
    weight_kg: float
    muscle_mass_kg: float
    body_fat_pct: float
    visceral_fat: float | None = None
    bmi: float | None = None
    inbody_score: int | None = None


class FriendOut(FriendUserOut):
    latest: FriendMainMetrics | None = None
    weight_delta: float | None = None
    muscle_delta: float | None = None
    fat_delta: float | None = None


class FriendRequestOut(BaseModel):
    request_id: int
    user_id: int
    display_name: str
    avatar_url: str | None = None
    created_at: str


class FriendRequestsOut(BaseModel):
    incoming: list[FriendRequestOut]
    outgoing: list[FriendRequestOut]


class FriendRequestIn(BaseModel):
    query: str = Field(min_length=1, max_length=254)


class FriendRequestResult(BaseModel):
    status: str
    friendship_id: int
    user: FriendUserOut


class FriendProgressOut(BaseModel):
    friend: FriendUserOut
    latest: FriendMainMetrics | None = None
    series: list[FriendMainMetrics] = Field(default_factory=list)


class Message(BaseModel):
    detail: str
