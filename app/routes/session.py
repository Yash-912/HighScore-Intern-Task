"""API routes for the adaptive diagnostic engine.

Thin orchestration layer — delegates math to app.engine.irt,
database ops to app.db.queries, and AI to app.ai.insights.
"""

from datetime import UTC, datetime

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, HTTPException

from app.config import settings
from app.db.queries import (
    create_session,
    get_all_questions,
    get_db,
    get_question_by_id,
    get_session,
    push_response,
    update_session,
)
from app.engine.irt import (
    difficulty_label,
    difficulty_to_logit,
    proficiency_label,
    select_next_question,
    should_stop_test,
    theta_to_proficiency,
    update_theta,
)
from app.models.schemas import (
    QuestionOut,
    SessionSummary,
    StartSessionRequest,
    StartSessionResponse,
    SubmitAnswerRequest,
    SubmitAnswerResponse,
    UserSessionDocument,
)

router = APIRouter()


def _validate_object_id(session_id: str) -> None:
    """Raise 400 if session_id is not a valid ObjectId."""
    try:
        ObjectId(session_id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Invalid session ID format.")


# ── POST /session/start ──────────────────────────────────────────────────────


@router.post("/session/start", response_model=StartSessionResponse)
async def start_session(body: StartSessionRequest | None = None):
    """Create a new adaptive test session."""
    db = await get_db()
    session_doc = UserSessionDocument(
        user_id=body.user_id if body else None,
        theta=settings.initial_theta,
    )
    session_id = await create_session(db, session_doc.model_dump())
    return StartSessionResponse(session_id=session_id)


# ── GET /session/{id}/next-question ──────────────────────────────────────────


@router.get("/session/{session_id}/next-question", response_model=QuestionOut)
async def next_question(session_id: str):
    """Fetch the next adaptively-selected question for the session."""
    _validate_object_id(session_id)
    db = await get_db()
    session = await get_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    if session["status"] == "completed":
        raise HTTPException(status_code=400, detail="Test is already completed. Fetch the summary.")

    # Check if test should end
    num_answered = len(session["responses"])
    if should_stop_test(
        num_answered, session["se"], settings.max_questions,
        settings.se_threshold, settings.min_questions,
    ):
        await update_session(db, session_id, {"status": "completed", "updated_at": datetime.now(UTC)})
        raise HTTPException(status_code=400, detail="Test is complete. Fetch the summary.")

    # Get all questions, filter out already-asked ones
    all_questions = await get_all_questions(db)
    asked_ids = {r["question_id"] for r in session["responses"]}
    available = [q for q in all_questions if str(q["_id"]) not in asked_ids]

    if not available:
        await update_session(db, session_id, {"status": "completed", "updated_at": datetime.now(UTC)})
        raise HTTPException(status_code=400, detail="No more questions available. Fetch the summary.")

    # Build recent topic list for content balancing
    recent_topics = [r["topic"] for r in session["responses"]]

    # Select next question via Maximum Fisher Information (with content balancing)
    selected = select_next_question(session["theta"], available, recent_topics=recent_topics)
    if selected is None:
        raise HTTPException(status_code=500, detail="Question selection failed.")

    return QuestionOut(
        question_id=str(selected["_id"]),
        text=selected["text"],
        options=selected["options"],
        topic=selected["topic"],
        difficulty_label=difficulty_label(selected["difficulty"]),
        question_number=num_answered + 1,
        total_questions=settings.max_questions,
    )


# ── POST /session/{id}/submit-answer ─────────────────────────────────────────


@router.post(
    "/session/{session_id}/submit-answer/{question_id}",
    response_model=SubmitAnswerResponse,
)
async def submit_answer_for_question(
    session_id: str, question_id: str, body: SubmitAnswerRequest
):
    """Submit an answer for a specific question."""
    _validate_object_id(session_id)
    _validate_object_id(question_id)
    db = await get_db()

    session = await get_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")
    if session["status"] == "completed":
        raise HTTPException(status_code=400, detail="Test is already completed.")

    # Prevent duplicate submissions
    already_answered = {r["question_id"] for r in session["responses"]}
    if question_id in already_answered:
        raise HTTPException(status_code=400, detail="Question already answered.")

    question = await get_question_by_id(db, question_id)
    if not question:
        raise HTTPException(status_code=404, detail="Question not found.")

    is_correct = body.answer.strip().lower() == question["correct_answer"].strip().lower()

    # Build the full response history for IRT estimation
    irt_responses = []
    for r in session["responses"]:
        irt_responses.append({
            "a": r["discrimination"],
            "b": difficulty_to_logit(r["difficulty"]),
            "is_correct": r["is_correct"],
        })
    # Add current response
    irt_responses.append({
        "a": question["discrimination"],
        "b": difficulty_to_logit(question["difficulty"]),
        "is_correct": is_correct,
    })

    # Update θ using Newton-Raphson MLE on ALL responses
    new_theta, new_se = update_theta(settings.initial_theta, irt_responses)

    # Record response
    response_record = {
        "question_id": question_id,
        "topic": question["topic"],
        "difficulty": question["difficulty"],
        "discrimination": question["discrimination"],
        "answered": body.answer.strip(),
        "correct_answer": question["correct_answer"],
        "is_correct": is_correct,
        "theta_after": new_theta,
        "se_after": new_se,
        "timestamp": datetime.now(UTC),
    }
    await push_response(db, session_id, response_record)
    await update_session(db, session_id, {
        "theta": new_theta,
        "se": new_se,
        "updated_at": datetime.now(UTC),
    })

    num_answered = len(session["responses"]) + 1
    test_complete = should_stop_test(
        num_answered, new_se, settings.max_questions,
        settings.se_threshold, settings.min_questions,
    )

    if test_complete:
        await update_session(db, session_id, {"status": "completed", "updated_at": datetime.now(UTC)})

    questions_remaining = max(0, settings.max_questions - num_answered)

    return SubmitAnswerResponse(
        is_correct=is_correct,
        correct_answer=question["correct_answer"],
        current_theta=round(new_theta, 4),
        current_se=round(new_se, 4),
        questions_remaining=questions_remaining,
        test_complete=test_complete,
        message="Correct!" if is_correct else f"Incorrect. The answer was: {question['correct_answer']}",
    )


# ── GET /session/{id}/summary ────────────────────────────────────────────────


@router.get("/session/{session_id}/summary", response_model=SessionSummary)
async def get_summary(session_id: str):
    """Get session summary with topic breakdown and AI-generated study plan."""
    _validate_object_id(session_id)
    db = await get_db()
    session = await get_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found.")

    responses = session["responses"]
    if not responses:
        raise HTTPException(status_code=400, detail="No questions answered yet.")

    total = len(responses)
    correct = sum(1 for r in responses if r["is_correct"])

    # Topic breakdown
    topic_stats: dict[str, dict] = {}
    for r in responses:
        topic = r["topic"]
        if topic not in topic_stats:
            topic_stats[topic] = {"total": 0, "correct": 0, "avg_difficulty": 0.0}
        topic_stats[topic]["total"] += 1
        topic_stats[topic]["correct"] += 1 if r["is_correct"] else 0
        topic_stats[topic]["avg_difficulty"] += r["difficulty"]

    for topic in topic_stats:
        t = topic_stats[topic]
        t["avg_difficulty"] = round(t["avg_difficulty"] / t["total"], 2)
        t["accuracy"] = round(t["correct"] / t["total"], 2)

    # Generate AI study plan if not already cached
    study_plan = session.get("study_plan")
    if study_plan is None and session["status"] == "completed":
        from app.ai.insights import generate_study_plan

        study_plan = await generate_study_plan(
            theta=session["theta"],
            responses=responses,
            topic_stats=topic_stats,
        )
        if study_plan:
            await update_session(db, session_id, {"study_plan": study_plan})

    return SessionSummary(
        session_id=session_id,
        total_questions=total,
        correct_count=correct,
        accuracy=round(correct / total, 2),
        final_theta=round(session["theta"], 4),
        final_se=round(session["se"], 4),
        proficiency_label=proficiency_label(session["theta"]),
        topic_breakdown=topic_stats,
        study_plan=study_plan,
    )
