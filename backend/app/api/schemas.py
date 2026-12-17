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


class PdfJobOut(BaseModel):
    id: str
    status: str
    error: str | None = None
    error_code: str | None = None
    error_details: dict | None = None
    measurement_id: int | None = None
    measurement: MeasurementOut | None = None


class UserOut(BaseModel):
    id: int
    email: str | None
    display_name: str
    avatar_url: str | None
    sex: str | None = None
    birth_date: str | None = None
    partner_id: int | None = None
    goal_weight_kg: float | None = None
    goal_body_fat_pct: float | None = None
    goal_muscle_mass_kg: float | None = None
    friend_code: str
    has_password: bool
    email_verified: bool = True
    is_admin: bool = False


class ProfileUpdateIn(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    sex: str | None = None
    birth_date: str | None = Field(default=None, max_length=10)
    current_password: str | None = Field(default=None, max_length=256)


class GoalsIn(BaseModel):
    weight_kg: float | None = Field(default=None, ge=20, le=500)
    body_fat_pct: float | None = Field(default=None, ge=0, le=80)
    muscle_mass_kg: float | None = Field(default=None, ge=0, le=300)


class NotificationSettingsIn(BaseModel):
    new_report: bool = True
    inactivity: bool = True
    goals: bool = True
    training: bool = True
    messages: bool = True
    training_time: str = Field(default="09:00", max_length=5)
    training_days: list[int] = Field(default_factory=list, max_length=7)
    training_schedule: dict[int, str] | None = None


class PushSubscriptionIn(BaseModel):
    endpoint: str = Field(max_length=2000)
    keys: dict[str, str] = Field(default_factory=dict)


class PushEndpointIn(BaseModel):
    endpoint: str = Field(max_length=2000)


class NotificationSettingsOut(NotificationSettingsIn):
    push_available: bool = False
    push_subscriptions: int = 0
    vapid_public_key: str | None = None
    training_times: dict[int, str] = Field(default_factory=dict)


class ProfileUpdateResult(BaseModel):
    user: UserOut
    email_changed: bool = False
    verification_sent: bool = False
    verification_url: str | None = None


class RegisterIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)
    display_name: str | None = Field(default=None, max_length=80)
    invite_code: str | None = Field(default=None, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class AuthProvidersOut(BaseModel):
    email: bool = True
    invite_required: bool = False


class RegisterResult(BaseModel):
    detail: str
    email_sent: bool
    verification_url: str | None = None
    auto_login: bool = False


class ResendVerificationIn(BaseModel):
    email: str = Field(max_length=254)


class VerifyEmailIn(BaseModel):
    token: str = Field(min_length=10, max_length=512)


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=10, max_length=512)
    new_password: str = Field(max_length=256)


class FriendUserOut(BaseModel):
    id: int
    display_name: str
    avatar_url: str | None = None
    sex: str | None = None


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


class PartnerIn(BaseModel):
    friend_id: int | None = None


class FriendRequestResult(BaseModel):
    status: str
    friendship_id: int
    user: FriendUserOut


class FriendProgressOut(BaseModel):
    friend: FriendUserOut
    latest: FriendMainMetrics | None = None
    series: list[FriendMainMetrics] = Field(default_factory=list)


class ChatAttachmentOut(BaseModel):
    id: int
    kind: str
    mime: str
    width: int | None = None
    height: int | None = None
    size_bytes: int
    url: str
    view_once: bool = False
    duration_ms: int | None = None


class ChatMessageOut(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    sender_name: str
    text: str | None = None
    attachment: ChatAttachmentOut | None = None
    edited_at: str | None = None
    created_at: str
    mine: bool


class ChatMessagePage(BaseModel):
    messages: list[ChatMessageOut]
    has_more: bool


class ChatPeerOut(BaseModel):
    id: int
    display_name: str
    avatar_url: str | None = None


class ChatConversationOut(BaseModel):
    id: int
    peer: ChatPeerOut
    last_message: str | None = None
    last_message_at: str | None = None
    unread: int = 0


class ChatMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class CreateConversationIn(BaseModel):
    friend_id: int


class AdminSessionOut(BaseModel):
    created_at: str
    expires_at: int
    ip: str | None = None
    user_agent: str | None = None


class LoginEventOut(BaseModel):
    id: int
    user_id: int | None = None
    email: str | None = None
    display_name: str | None = None
    ip: str | None = None
    user_agent: str | None = None
    success: bool
    method: str
    reason: str | None = None
    created_at: str


class AdminUserOut(BaseModel):
    id: int
    email: str | None
    display_name: str
    avatar_url: str | None
    sex: str | None
    friend_code: str
    email_verified: bool
    is_admin: bool
    created_at: str


class AdminUserDetails(BaseModel):
    user: UserOut
    sessions: list[AdminSessionOut]
    measurements_count: int
    recent_logins: list[LoginEventOut]


class AdminAccessIn(BaseModel):
    is_admin: bool


class AdminSessionsResult(BaseModel):
    sessions_terminated: int



