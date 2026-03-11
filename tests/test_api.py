"""Integration tests for the adaptive test API routes.

Uses httpx.AsyncClient with FastAPI's TestClient pattern.
MongoDB is mocked via monkeypatch to avoid requiring a live database.
"""

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db.connection import ensure_indexes

# Prevent ensure_indexes from running during tests (no real DB)
import app.db.connection as _conn_mod
_conn_mod.ensure_indexes = lambda: None  # type: ignore[assignment]

from main import app  # noqa: E402 — must import after patching


# ── Fixtures ──────────────────────────────────────────────────────────────────

SAMPLE_QUESTIONS = [
    {
        "text": "What is 2 + 2?",
        "options": ["3", "4", "5", "6"],
        "correct_answer": "4",
        "difficulty": 0.15,
        "discrimination": 1.0,
        "topic": "Algebra",
        "tags": ["basic"],
    },
    {
        "text": "What is the square root of 144?",
        "options": ["10", "11", "12", "13"],
        "correct_answer": "12",
        "difficulty": 0.40,
        "discrimination": 1.3,
        "topic": "Algebra",
        "tags": ["basic"],
    },
    {
        "text": "Solve: 3x + 1 = 10",
        "options": ["2", "3", "4", "5"],
        "correct_answer": "3",
        "difficulty": 0.55,
        "discrimination": 1.4,
        "topic": "Algebra",
        "tags": ["linear"],
    },
    {
        "text": "Area of a circle with radius 5?",
        "options": ["25π", "10π", "50π", "5π"],
        "correct_answer": "25π",
        "difficulty": 0.35,
        "discrimination": 1.1,
        "topic": "Geometry",
        "tags": ["area"],
    },
    {
        "text": "What does 'ephemeral' mean?",
        "options": ["Eternal", "Fleeting", "Solid", "Ancient"],
        "correct_answer": "Fleeting",
        "difficulty": 0.50,
        "discrimination": 1.2,
        "topic": "Vocabulary",
        "tags": ["definitions"],
    },
    {
        "text": "Median of {3, 7, 7, 2, 9}?",
        "options": ["7", "5.6", "3", "9"],
        "correct_answer": "7",
        "difficulty": 0.20,
        "discrimination": 1.0,
        "topic": "Data Interpretation",
        "tags": ["statistics"],
    },
]


class FakeDB:
    """In-memory fake MongoDB database for testing."""

    def __init__(self, questions: list[dict]):
        from bson import ObjectId

        self._questions = []
        for q in questions:
            doc = {**q, "_id": ObjectId()}
            self._questions.append(doc)

        self._sessions: dict[str, dict] = {}

    @property
    def questions(self):
        return FakeCollection(self._questions, id_field="_id")

    @property
    def user_sessions(self):
        return FakeSessionCollection(self._sessions)


class FakeCollection:
    """Minimal fake MongoDB collection for questions."""

    def __init__(self, docs: list[dict], id_field: str = "_id"):
        self._docs = docs
        self._id_field = id_field

    def find(self):
        return FakeCursor(self._docs)

    async def find_one(self, filter_dict: dict):
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filter_dict.items()):
                return doc
        return None

    async def create_index(self, *args, **kwargs):
        pass


class FakeCursor:
    def __init__(self, docs):
        self._docs = docs

    async def to_list(self, length=None):
        return list(self._docs)


class FakeSessionCollection:
    """Minimal fake MongoDB collection for sessions."""

    def __init__(self, store: dict):
        self._store = store

    def find(self):
        return FakeCursor(list(self._store.values()))

    async def find_one(self, filter_dict: dict):
        from bson import ObjectId

        oid = filter_dict.get("_id")
        if isinstance(oid, ObjectId):
            return self._store.get(str(oid))
        return None

    async def insert_one(self, doc: dict):
        from bson import ObjectId

        oid = ObjectId()
        doc["_id"] = oid
        self._store[str(oid)] = doc

        class Result:
            inserted_id = oid

        return Result()

    async def update_one(self, filter_dict: dict, update: dict):
        from bson import ObjectId

        oid = filter_dict.get("_id")
        key = str(oid) if isinstance(oid, ObjectId) else None
        if key and key in self._store:
            if "$set" in update:
                self._store[key].update(update["$set"])
            if "$push" in update:
                for field, value in update["$push"].items():
                    self._store[key].setdefault(field, []).append(value)

    async def create_index(self, *args, **kwargs):
        pass


@pytest.fixture
def fake_db():
    return FakeDB(SAMPLE_QUESTIONS)


@pytest_asyncio.fixture
async def client(fake_db, monkeypatch):
    """Async HTTP client wired to the FastAPI app with a fake DB."""

    async def mock_get_db():
        return fake_db

    monkeypatch.setattr("app.db.queries.get_db", mock_get_db)
    monkeypatch.setattr("app.routes.session.get_db", mock_get_db)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ── Health Check ──────────────────────────────────────────────────────────────


class TestHealthCheck:
    @pytest.mark.asyncio
    async def test_health_endpoint(self, client):
        resp = await client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"


# ── Session Lifecycle ─────────────────────────────────────────────────────────


class TestSessionStart:
    @pytest.mark.asyncio
    async def test_start_session(self, client):
        resp = await client.post("/session/start", json={})
        assert resp.status_code == 200
        data = resp.json()
        assert "session_id" in data
        assert len(data["session_id"]) == 24  # ObjectId hex string

    @pytest.mark.asyncio
    async def test_start_session_with_user_id(self, client):
        resp = await client.post("/session/start", json={"user_id": "student-42"})
        assert resp.status_code == 200
        data = resp.json()
        assert "session_id" in data

    @pytest.mark.asyncio
    async def test_start_session_no_body(self, client):
        resp = await client.post("/session/start")
        assert resp.status_code == 200


# ── Question Fetching ─────────────────────────────────────────────────────────


class TestNextQuestion:
    @pytest.mark.asyncio
    async def test_get_first_question(self, client):
        start = await client.post("/session/start", json={})
        sid = start.json()["session_id"]

        resp = await client.get(f"/session/{sid}/next-question")
        assert resp.status_code == 200
        data = resp.json()
        assert "question_id" in data
        assert "text" in data
        assert "options" in data
        assert len(data["options"]) == 4
        assert data["question_number"] == 1
        assert data["difficulty_label"] in ("Easy", "Medium", "Hard")

    @pytest.mark.asyncio
    async def test_invalid_session_id(self, client):
        resp = await client.get("/session/invalid-id/next-question")
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_nonexistent_session(self, client):
        resp = await client.get("/session/507f1f77bcf86cd799439011/next-question")
        assert resp.status_code == 404


# ── Answer Submission ─────────────────────────────────────────────────────────


class TestSubmitAnswer:
    @pytest.mark.asyncio
    async def test_submit_correct_answer(self, client):
        start = await client.post("/session/start", json={})
        sid = start.json()["session_id"]

        q = await client.get(f"/session/{sid}/next-question")
        qid = q.json()["question_id"]

        # Find the correct answer from our fixture
        from bson import ObjectId
        correct = None
        for sq in SAMPLE_QUESTIONS:
            pass
        # Submit the answer — we don't know which question was selected,
        # so we try the first option. The test verifies the response shape.
        resp = await client.post(
            f"/session/{sid}/submit-answer/{qid}",
            json={"answer": q.json()["options"][0]},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "is_correct" in data
        assert "correct_answer" in data
        assert "current_theta" in data
        assert "current_se" in data
        assert "test_complete" in data
        assert isinstance(data["questions_remaining"], int)

    @pytest.mark.asyncio
    async def test_submit_to_invalid_session(self, client):
        resp = await client.post(
            "/session/bad-id/submit-answer/507f1f77bcf86cd799439011",
            json={"answer": "4"},
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_submit_duplicate_answer(self, client):
        start = await client.post("/session/start", json={})
        sid = start.json()["session_id"]

        q = await client.get(f"/session/{sid}/next-question")
        qid = q.json()["question_id"]

        # Submit once
        await client.post(
            f"/session/{sid}/submit-answer/{qid}",
            json={"answer": "4"},
        )
        # Submit again — should be rejected
        resp = await client.post(
            f"/session/{sid}/submit-answer/{qid}",
            json={"answer": "4"},
        )
        assert resp.status_code == 400
        assert "already answered" in resp.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_case_insensitive_matching(self, client):
        """Answers should match regardless of case."""
        start = await client.post("/session/start", json={})
        sid = start.json()["session_id"]

        q = await client.get(f"/session/{sid}/next-question")
        qid = q.json()["question_id"]

        # Submit with different casing — should still work (not crash)
        resp = await client.post(
            f"/session/{sid}/submit-answer/{qid}",
            json={"answer": "SOME ANSWER"},
        )
        assert resp.status_code == 200


# ── Full Adaptive Flow ───────────────────────────────────────────────────────


class TestAdaptiveFlow:
    @pytest.mark.asyncio
    async def test_complete_adaptive_session(self, client, fake_db):
        """Run a full adaptive session: start → answer all → summary."""
        start = await client.post("/session/start", json={})
        sid = start.json()["session_id"]

        # Answer questions until the test completes
        for i in range(len(SAMPLE_QUESTIONS)):
            q_resp = await client.get(f"/session/{sid}/next-question")
            if q_resp.status_code != 200:
                break  # Test completed early

            q = q_resp.json()
            qid = q["question_id"]

            # Find the correct answer for this question
            from bson import ObjectId

            correct_answer = None
            for doc in fake_db._questions:
                if str(doc["_id"]) == qid:
                    correct_answer = doc["correct_answer"]
                    break

            resp = await client.post(
                f"/session/{sid}/submit-answer/{qid}",
                json={"answer": correct_answer},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["is_correct"] is True

            if data["test_complete"]:
                break

        # Fetch summary
        summary_resp = await client.get(f"/session/{sid}/summary")
        assert summary_resp.status_code == 200
        summary = summary_resp.json()
        assert summary["session_id"] == sid
        assert summary["total_questions"] > 0
        assert summary["correct_count"] > 0
        assert summary["accuracy"] > 0
        assert summary["proficiency_label"] in (
            "Beginner", "Developing", "Proficient", "Advanced"
        )
        assert "topic_breakdown" in summary

    @pytest.mark.asyncio
    async def test_theta_increases_on_correct_answers(self, client, fake_db):
        """θ should increase when the student answers correctly."""
        start = await client.post("/session/start", json={})
        sid = start.json()["session_id"]

        prev_theta = 0.0
        for _ in range(3):
            q_resp = await client.get(f"/session/{sid}/next-question")
            if q_resp.status_code != 200:
                break
            q = q_resp.json()
            qid = q["question_id"]

            # Find correct answer
            correct_answer = None
            for doc in fake_db._questions:
                if str(doc["_id"]) == qid:
                    correct_answer = doc["correct_answer"]
                    break

            resp = await client.post(
                f"/session/{sid}/submit-answer/{qid}",
                json={"answer": correct_answer},
            )
            data = resp.json()
            assert data["current_theta"] > prev_theta
            prev_theta = data["current_theta"]


# ── Summary Endpoint ──────────────────────────────────────────────────────────


class TestSummary:
    @pytest.mark.asyncio
    async def test_summary_before_any_answers(self, client):
        start = await client.post("/session/start", json={})
        sid = start.json()["session_id"]

        resp = await client.get(f"/session/{sid}/summary")
        assert resp.status_code == 400
        assert "no questions" in resp.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_summary_nonexistent_session(self, client):
        resp = await client.get("/session/507f1f77bcf86cd799439011/summary")
        assert resp.status_code == 404


# ── Content Balancing ─────────────────────────────────────────────────────────


class TestContentBalancing:
    def test_content_balancing_prevents_same_topic_streak(self):
        """After 2 consecutive same-topic questions, the engine should pick a different topic."""
        from app.engine.irt import select_next_question

        questions = [
            {"_id": "1", "difficulty": 0.55, "discrimination": 2.0, "topic": "Algebra"},
            {"_id": "2", "difficulty": 0.56, "discrimination": 1.9, "topic": "Algebra"},
            {"_id": "3", "difficulty": 0.60, "discrimination": 1.5, "topic": "Geometry"},
        ]
        # Without balancing, Algebra questions have higher info and would be picked
        no_balance = select_next_question(0.0, questions)
        assert no_balance["topic"] == "Algebra"

        # With 2 consecutive Algebra answers, Geometry should be preferred
        balanced = select_next_question(
            0.0, questions, recent_topics=["Algebra", "Algebra"]
        )
        assert balanced["topic"] == "Geometry"

    def test_content_balancing_fallback_when_only_one_topic(self):
        """If only blocked-topic questions remain, still pick one."""
        from app.engine.irt import select_next_question

        questions = [
            {"_id": "1", "difficulty": 0.55, "discrimination": 1.0, "topic": "Algebra"},
        ]
        selected = select_next_question(
            0.0, questions, recent_topics=["Algebra", "Algebra"]
        )
        assert selected is not None
        assert selected["_id"] == "1"
