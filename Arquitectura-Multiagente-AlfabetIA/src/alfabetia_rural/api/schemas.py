from __future__ import annotations

from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

from alfabetia_rural.domain.auth import AuthenticatedUser
from alfabetia_rural.domain.enums import ReviewStatus
from alfabetia_rural.domain.models import (
    AgentDecision,
    AuditRecord,
    FairnessDecision,
    LiteracyRoute,
    MentalModel,
    NormalizedSegment,
    OfflineDelta,
    ProbeSuggestion,
    ReviewItem,
    Segment,
)

DEFAULT_PAGE_LIMIT = 50
MAX_PAGE_LIMIT = 200

T = TypeVar("T")


class PaginationParams(BaseModel):
    limit: int = Field(default=DEFAULT_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT)
    offset: int = Field(default=0, ge=0)


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=MAX_PAGE_LIMIT)
    offset: int = Field(ge=0)
    has_more: bool

    @classmethod
    def create(
        cls,
        *,
        items: list[T],
        total: int,
        limit: int,
        offset: int,
    ) -> PaginatedResponse[T]:
        return cls(
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        )


class HealthResponse(BaseModel):
    status: str
    llm_provider: str
    llm_model: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    channel: str = "text"
    session_id: str | None = None
    consent: dict[str, Any] | None = None


class EventProcessResponse(BaseModel):
    status: Literal["ok", "ok_with_review", "review", "blocked"]
    stage: str | None = None
    reasons: list[str] | None = None
    review_id: str | None = None
    delta_id: str | None = None
    curriculum_review_id: str | None = None
    governance: AgentDecision | None = None
    segment: NormalizedSegment | None = None
    probe: ProbeSuggestion | None = None
    mental_model: MentalModel | None = None
    route: LiteracyRoute | None = None
    fairness: FairnessDecision | None = None


class ChatTurnResponse(BaseModel):
    status: Literal["ok", "blocked"]
    stage: str | None = None
    reasons: list[str] | None = None
    assistant_message: str | None = None
    conversation_control: dict[str, Any] | None = None
    mental_model: MentalModel | None = None
    open_gaps: list[dict[str, Any]] = Field(default_factory=list)
    risk_flags: list[dict[str, Any]] = Field(default_factory=list)


class DialogueTurnResponse(BaseModel):
    turn_id: str
    role: str
    text: str
    created_at: str


class ParticipantSummary(BaseModel):
    pid: str
    revision: int
    confidence: float
    nodes: int
    edges: int


class ParticipantConsentSummary(BaseModel):
    pid: str
    consent: dict[str, bool]
    full_revoke_at: str | None = None
    revocations_count: int = Field(ge=0)


class ReviewResolutionResponse(BaseModel):
    review_id: str
    status: ReviewStatus


class ColdStartResponse(BaseModel):
    outcomes: list[EventProcessResponse]
    mental_models: list[MentalModel]
    segments: list[Segment]
    segment_routes: dict[str, LiteracyRoute]
    reviews: list[ReviewItem]
    deltas: list[OfflineDelta]
    audit: list[AuditRecord]


class DashboardSummaryResponse(BaseModel):
    active_participants: int = Field(ge=0)
    pending_reviews: int = Field(ge=0)
    pending_deltas: int = Field(ge=0)
    latest_segment: Segment | None = None


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=256)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=4096)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=4096)
    revoke_all: bool = False


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(ge=1)
    user: AuthenticatedUser


class LogoutResponse(BaseModel):
    status: Literal["ok"] = "ok"
    revoked_tokens: int = Field(ge=0)
