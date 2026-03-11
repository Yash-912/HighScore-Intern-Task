"""Pydantic schemas for request/response validation and MongoDB document shapes."""

from datetime import UTC, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── MongoDB Document Shapes ──────────────────────────────────────────────────


class QuestionDocument(BaseModel):
    """Shape of a document in the `questions` collection."""

    text: str
    options: list[str] = Field(min_length=4, max_length=4)
    correct_answer: str
    difficulty: float = Field(ge=0.1, le=1.0, description="IRT difficulty parameter b (mapped to logit scale internally)")
    discrimination: float = Field(ge=0.5, le=2.5, description="IRT discrimination parameter a")
    topic: str
    tags: list[str] = Field(default_factory=list)


class ResponseRecord(BaseModel):
    """A single question-response pair within a session."""

    question_id: str
    topic: str
    difficulty: float
    discrimination: float
    answered: str
    correct_answer: str
    is_correct: bool
    theta_after: float
    se_after: float
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SessionStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"


class UserSessionDocument(BaseModel):
    """Shape of a document in the `user_sessions` collection."""

    user_id: Optional[str] = None
    theta: float = 0.0
    se: float = 1.0  # Standard error — starts high (uncertain)
    status: SessionStatus = SessionStatus.ACTIVE
    responses: list[ResponseRecord] = Field(default_factory=list)
    study_plan: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


# ── API Schemas ───────────────────────────────────────────────────────────────


class StartSessionRequest(BaseModel):
    user_id: Optional[str] = None


class StartSessionResponse(BaseModel):
    session_id: str
    message: str = "Session started. Fetch your first question."


class QuestionOut(BaseModel):
    question_id: str
    text: str
    options: list[str]
    topic: str
    difficulty_label: str  # "Easy" / "Medium" / "Hard" — hide raw number
    question_number: int
    total_questions: int


class SubmitAnswerRequest(BaseModel):
    answer: str


class SubmitAnswerResponse(BaseModel):
    is_correct: bool
    correct_answer: str
    current_theta: float
    current_se: float
    questions_remaining: int
    test_complete: bool
    message: str


class SessionSummary(BaseModel):
    session_id: str
    total_questions: int
    correct_count: int
    accuracy: float
    final_theta: float
    final_se: float
    proficiency_label: str
    topic_breakdown: dict[str, dict]
    study_plan: Optional[str] = None
