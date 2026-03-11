# ⚡ HighScore — AI-Driven Adaptive Diagnostic Engine

An **AI-powered 1-Dimension Adaptive Testing Prototype** that determines a student's GRE proficiency by dynamically selecting questions using **2-Parameter Item Response Theory (2PL)** with **MAP (Maximum A Posteriori)** estimation. Features a BYJU's-inspired frontend and an LLM-generated personalized study plan.

> **Live Demo**: Start the server and visit `http://localhost:8001` — no separate frontend build step needed.

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [Frontend](#frontend)
- [API Reference](#api-reference)
- [Adaptive Algorithm Deep-Dive](#adaptive-algorithm--how-it-works)
- [AI Study Plan Generation](#ai-study-plan-generation)
- [Testing](#testing)
- [AI Log](#ai-log)

---

## Features

| Feature | Description |
|---------|-------------|
| **Adaptive Question Selection** | Maximum Fisher Information criterion picks the most informative question at each step |
| **Content Balancing** | Limits consecutive same-topic questions to ensure broad coverage across the item pool |
| **Bayesian Ability Estimation** | MAP estimation with Gaussian prior N(0, 1.5²) prevents θ divergence — the approach used in operational CAT systems |
| **Real-time θ Tracking** | Frontend gauge and canvas chart show ability estimate evolving across questions |
| **AI Study Plans** | ChatGPT (via OpenRouter) generates 3-step personalized study plans from structured performance data — uses AsyncOpenAI to avoid blocking the event loop |
| **Early Stopping** | Test ends early when Standard Error drops below 0.3 — fewer questions for confident estimates |
| **25 Calibrated GRE Questions** | Across 5 topics with differentiated difficulty and discrimination parameters |
| **Session TTL** | Abandoned sessions auto-expire after 24 hours via MongoDB TTL index |
| **Interactive Frontend** | BYJU's-inspired Orange/White/Black UI with animated transitions, feedback overlays, and results dashboard |
| **Rule-Based Fallback** | Generates study plans without an API key using topic accuracy heuristics |

---

## Architecture

```
D:\HighScores/
├── main.py                          ← FastAPI entry + lifespan (indexes on startup)
├── requirements.txt                 ← Python dependencies
├── .env.example                     ← Environment template
├── app/
│   ├── config.py                    ← Settings via pydantic-settings (.env)
│   ├── models/schemas.py            ← Pydantic v2 models for API & MongoDB docs
│   ├── db/
│   │   ├── connection.py            ← Async MongoDB client + TTL index setup
│   │   └── queries.py               ← Thin CRUD helpers (no business logic)
│   ├── engine/irt.py                ← Pure IRT math + content balancing (zero deps)
│   ├── ai/insights.py               ← AsyncOpenAI singleton (ChatGPT via OpenRouter)
│   ├── routes/session.py            ← API route handlers (thin orchestration)
│   └── seed/seed_questions.py       ← Idempotent question seeder (25 GRE questions)
├── frontend/
│   ├── index.html                   ← Single-page app shell
│   ├── style.css                    ← Orange/White/Black theme (BYJU's-inspired)
│   └── app.js                       ← API integration, θ chart, adaptive test flow
└── tests/
    ├── test_irt.py                  ← 27 unit tests for the IRT engine
    ├── test_api.py                  ← 17 integration tests for the API routes
    └── diagnose_bugs.py             ← Diagnostic script for IRT edge cases
```

### Separation of Concerns

```
┌──────────────────────┐
│   Frontend (HTML/JS) │  ← Presentation only, calls REST API
├──────────────────────┤
│   Routes (session.py)│  ← Thin orchestration (no math, no DB logic)
├──────────┬───────────┤
│ IRT Engine│  DB Layer │  ← Pure math (testable) │ async MongoDB
│ (irt.py)  │(queries.py)│
├──────────┴───────────┤
│   AI Insights        │  ← LLM integration with fallback
└──────────────────────┘
```

The IRT engine (`app/engine/irt.py`) is a **pure Python module** with no knowledge of FastAPI, MongoDB, or any HTTP framework. It can be unit-tested in complete isolation with zero mocking. Routes are thin orchestration — they call the engine for math and the DB layer for persistence.

---

## Tech Stack

| Component | Technology | Why |
|-----------|-----------|-----|
| **Backend** | FastAPI | Async-native, auto-generated OpenAPI docs, Pydantic integration |
| **Database** | MongoDB (motor) | Async driver, flexible schema for evolving question metadata |
| **AI** | OpenAI ChatGPT (via OpenRouter) | Flexible model routing, strong at educational content generation |
| **Frontend** | Vanilla HTML/CSS/JS | Zero build step, served directly by FastAPI via StaticFiles |
| **Config** | pydantic-settings | Type-safe env vars with validation |
| **Testing** | pytest + pytest-asyncio + httpx | 27 unit tests (IRT engine) + 17 integration tests (API routes) |

---

## Getting Started

### Prerequisites

- **Python 3.11+**
- **MongoDB** (local via `mongod` or [MongoDB Atlas](https://www.mongodb.com/atlas) free tier)
- **OpenRouter API key** (optional — a rule-based fallback generates study plans if no key is provided)

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/YOUR_USERNAME/HighScores.git
cd HighScores

# 2. Create and activate virtual environment
python -m venv .venv
# On Windows:
.venv\Scripts\activate
# On macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env — set your MongoDB URI and (optional) OpenRouter API key

# 5. Seed the question database (idempotent — safe to run multiple times)
python -m app.seed.seed_questions

# 6. Run the server
uvicorn main:app --reload --port 8001
```

### Access Points

| URL | Description |
|-----|-------------|
| `http://localhost:8001` | **Frontend** — Interactive adaptive test UI |
| `http://localhost:8001/docs` | **Swagger UI** — Interactive API documentation |
| `http://localhost:8001/redoc` | **ReDoc** — Alternative API docs |
| `http://localhost:8001/api/health` | **Health check** endpoint |

> **Note**: If port 8001 is occupied, use any available port: `uvicorn main:app --reload --port 8002`

---

## Frontend

The frontend is a single-page application with a BYJU's-inspired design in **Orange (#f97316) / White / Black**.

### Screens

| Screen | Description |
|--------|-------------|
| **Landing** | Hero section with feature chips, name input, and animated info cards |
| **Question** | Adaptive test with progress bar, real-time θ ability gauge, option cards, and correct/incorrect feedback overlay |
| **Loading** | Animated spinner while AI generates the study plan |
| **Results Dashboard** | 4 score cards (accuracy, proficiency, θ, questions), animated per-topic accuracy bars, θ journey canvas chart, and AI study plan |

### Screenshots Flow

```
[Landing Page] → Enter name → [Start Test]
       ↓
[Question Screen] → Select answer → [Feedback Overlay] → [Next Question]
       ↓ (after 10 questions or early stop)
[Loading Screen] → AI generates plan
       ↓
[Results Dashboard] → View breakdown → [Take Another Test]
```

---

## API Reference

### Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/health` | Health check — returns service status |
| `POST` | `/session/start` | Create a new adaptive test session |
| `GET` | `/session/{id}/next-question` | Get the next adaptively-selected question |
| `POST` | `/session/{id}/submit-answer/{question_id}` | Submit an answer — returns correctness, updated θ, SE |
| `GET` | `/session/{id}/summary` | Final report: stats, topic breakdown, AI study plan |

### Example Flow (cURL)

```bash
# 1. Start a session
curl -X POST http://localhost:8001/session/start \
  -H "Content-Type: application/json" \
  -d '{"user_id": "student_1"}'
# → {"session_id": "abc123...", "message": "Session started. Fetch your first question."}

# 2. Get first question
curl http://localhost:8001/session/abc123/next-question
# → {"question_id": "...", "text": "...", "options": [...], "topic": "Algebra", ...}

# 3. Submit answer
curl -X POST http://localhost:8001/session/abc123/submit-answer/QUESTION_ID \
  -H "Content-Type: application/json" \
  -d '{"answer": "4"}'
# → {"is_correct": true, "current_theta": 0.79, "current_se": 1.086, ...}

# 4. Repeat steps 2-3 until test_complete: true, then get summary
curl http://localhost:8001/session/abc123/summary
# → {topic_breakdown: {...}, study_plan: "...", proficiency_label: "Proficient", ...}
```

### Response Schemas

<details>
<summary><b>POST /session/start</b> — StartSessionResponse</summary>

```json
{
  "session_id": "string",
  "message": "Session started. Fetch your first question."
}
```
</details>

<details>
<summary><b>GET /session/{id}/next-question</b> — QuestionOut</summary>

```json
{
  "question_id": "string",
  "text": "What is the probability of...",
  "options": ["0.25", "0.50", "0.75", "1.00"],
  "topic": "Data Interpretation",
  "difficulty_label": "Medium",
  "question_number": 1,
  "total_questions": 10
}
```
</details>

<details>
<summary><b>POST /session/{id}/submit-answer/{qid}</b> — SubmitAnswerResponse</summary>

```json
{
  "is_correct": true,
  "correct_answer": "0.50",
  "current_theta": 0.7901,
  "current_se": 1.086,
  "questions_remaining": 9,
  "test_complete": false,
  "message": "Correct!"
}
```
</details>

<details>
<summary><b>GET /session/{id}/summary</b> — SessionSummary</summary>

```json
{
  "session_id": "string",
  "total_questions": 10,
  "correct_count": 7,
  "accuracy": 0.7,
  "final_theta": 1.24,
  "final_se": 0.42,
  "proficiency_label": "Proficient",
  "topic_breakdown": {
    "Algebra": {"total": 3, "correct": 2, "avg_difficulty": 0.55, "accuracy": 0.67},
    "...": "..."
  },
  "study_plan": "**Step 1: Strengthen Algebra Foundations**\n..."
}
```
</details>

---

## Adaptive Algorithm — How It Works

### Why IRT, Not a Naive Approach?

Most simple implementations use `difficulty += 0.1` for correct answers and `-0.1` for incorrect. This is **unstable** — a student who guesses correctly on a hard question gets an artificially inflated score. Real adaptive tests (GRE, GMAT, CAT exams) use **Item Response Theory** because it's mathematically grounded.

### The 2-Parameter Logistic Model (2PL)

Each question has two parameters:
- **b (difficulty)**: Where on the ability scale the question is most discriminating
- **a (discrimination)**: How sharply the question differentiates between ability levels

The probability that a student with ability **θ** answers correctly:

$$P(\text{correct} \mid \theta, a, b) = \frac{1}{1 + e^{-a(\theta - b)}}$$

### Ability Estimation — MAP with Bayesian Prior

After each response, we re-estimate θ using **Maximum A Posteriori (MAP)** estimation with a Gaussian prior $N(0, 1.5^2)$. This is the standard approach in operational CAT systems — it prevents the divergence that occurs with pure MLE when responses are uniform (all correct or all incorrect).

The MAP objective maximizes the **posterior** (likelihood × prior):

$$\theta_{MAP} = \arg\max_\theta \left[ \sum_i \left( x_i \log P_i + (1-x_i) \log(1-P_i) \right) - \frac{(\theta - \mu)^2}{2\sigma^2} \right]$$

Newton-Raphson iteratively finds the optimum:

$$\theta_{new} = \theta_{old} + \frac{\sum_i a_i(x_i - P_i) - \frac{\theta - \mu}{\sigma^2}}{-\sum_i a_i^2 P_i(1-P_i) - \frac{1}{\sigma^2}}$$

**Why MAP over MLE?**
- With 1 response, pure MLE pushes θ to ±4.0 (clamped) — SE explodes to 13+
- MAP with the N(0, 1.5²) prior keeps θ moderate (e.g., 0.79 after 1 correct) and SE reasonable (~1.09)
- As more items are answered, the likelihood dominates and the prior's influence fades — converging toward pure MLE

### Question Selection (Maximum Fisher Information + Content Balancing)

Instead of picking the question with the closest difficulty, we select the question that provides the **most statistical information** about the student's ability:

$$I(\theta) = a^2 \cdot P(\theta) \cdot (1 - P(\theta))$$

**Content Balancing**: To ensure broad topic coverage, the engine tracks recent question topics. If the last 2 questions were from the same topic, that topic is deprioritized — the next most informative question from a *different* topic is selected instead. This prevents the Fisher criterion from locking onto a single topic cluster.

This means:
- High-discrimination questions are preferred (they're better at separating ability levels)
- Questions at the student's current ability level are preferred (they're most informative)

### Early Stopping

The test can end early when the **Standard Error** drops below a threshold (default: 0.3), meaning we're confident enough in the estimate. This mimics how real CAT exams work — some students finish in fewer questions.

$$SE(\theta) = \frac{1}{\sqrt{\frac{1}{\sigma^2} + \sum_{i} I_i(\theta)}}$$

Note: The SE formula includes the prior information ($1/\sigma^2$), ensuring SE is always bounded and never explodes — even with extreme θ values.

---

## AI Study Plan Generation

After the test completes, the `/summary` endpoint sends structured performance data to **ChatGPT (via OpenRouter)**:
- Overall proficiency level and θ estimate
- Per-topic accuracy breakdown with average difficulty
- Full answer trajectory showing which questions were missed

The prompt is engineered to produce a **3-step study plan** that:
1. Targets specific weak topics identified in the data
2. Includes concrete, actionable activities (not generic advice)
3. Explains why each step addresses the student's specific weakness pattern

If no API key is configured, a **rule-based fallback** generates a reasonable plan based on topic accuracy scores.

---

## Testing

```bash
# Run the full test suite (44 tests — 27 unit + 17 integration)
pytest tests/ -v

# Run only IRT unit tests
pytest tests/test_irt.py -v

# Run only API integration tests
pytest tests/test_api.py -v

# Run the diagnostic script to verify IRT edge case handling
python tests/diagnose_bugs.py
```

### Test Coverage

| Test File | Tests | What's Verified |
|-----------|-------|-----------------|
| `test_irt.py` | 27 | Scale mapping, 2PL probability, Fisher Information, MAP estimation, question selection, stopping criteria |
| `test_api.py` | 17 | Health check, session CRUD, adaptive question flow, answer submission, duplicate prevention, case-insensitive matching, full adaptive session lifecycle, θ progression, content balancing |

### Sample Test Run

```
tests/test_irt.py::TestScaleMapping::test_difficulty_to_logit_boundaries    PASSED
tests/test_irt.py::TestProbabilityCorrect::test_at_difficulty_level         PASSED
tests/test_irt.py::TestFisherInformation::test_max_at_theta_equals_b       PASSED
tests/test_irt.py::TestUpdateTheta::test_map_prior_prevents_divergence     PASSED
tests/test_api.py::TestHealthCheck::test_health_endpoint                   PASSED
tests/test_api.py::TestSessionStart::test_start_session                    PASSED
tests/test_api.py::TestAdaptiveFlow::test_complete_adaptive_session         PASSED
tests/test_api.py::TestContentBalancing::test_content_balancing_prevents... PASSED
========================= 44 passed in 1.74s =========================
```

---

## AI Log

### How AI Tools Were Used in Development

1. **Question Generation**: Used Claude to draft 25 GRE-style questions with calibrated difficulty scores across 5 topics (Algebra, Geometry, Vocabulary, Reading Comprehension, Data Interpretation). Manually reviewed difficulty calibrations to ensure the discrimination parameters made sense — e.g., questions with subtle distractors got higher `a` values.

2. **IRT Implementation**: Used GitHub Copilot to scaffold the Newton-Raphson update loop. During live testing, discovered that pure MLE diverges to ±4.0 with as few as 1 response — SE exploded to 13+. Replaced MLE with MAP estimation using a Gaussian prior N(0, 1.5²), the standard approach in operational CAT systems (ETS GRE, GMAT). This required understanding the Bayesian posterior gradient and Hessian terms.

3. **Bug Discovery via Automated Testing**: Built a diagnostic script (`tests/diagnose_bugs.py`) that reproduced 5 bugs found during live PowerShell testing:
   - θ divergence to ±4.0 after 1 response (MLE with no regularization)
   - SE explosion (1/√(~0) at extreme θ)
   - Wild θ oscillation with mixed responses
   - Case-sensitive answer matching ("kind" ≠ "Kind")
   - Random question selection at extreme θ (all Fisher Info ≈ 0)

4. **Prompt Engineering**: Iterated on the study plan prompt with Claude. Initial versions produced generic advice ("study more math"). The final version passes structured data (topic breakdown, trajectory) which consistently produces specific, actionable plans.

5. **Frontend Development**: Used Copilot to build a BYJU's-inspired single-page app. The canvas-based θ journey chart with SE confidence band was designed to give students visual insight into how their ability estimate evolved.

6. **Architecture Decisions**: Used AI tools to evaluate FastAPI + motor (async MongoDB) vs. Flask + pymongo (sync). Chose FastAPI + motor because the async architecture properly handles concurrent test sessions without blocking.

### What AI Couldn't Solve

- **MAP vs MLE decision**: Recognizing that pure MLE fails with few responses required understanding the mathematical properties of the likelihood surface. AI suggested clamping θ, but the real fix was Bayesian regularization — this required psychometric domain knowledge.
- **Difficulty calibration**: Assigning realistic discrimination (`a`) parameters to questions required educational testing knowledge. AI suggested uniform values; proper calibration requires understanding which questions have better distractors.
- **Test design tradeoffs**: Deciding between early stopping (SE threshold) vs. fixed-length tests involves UX and psychometric tradeoffs that required human judgment.

---

## Configuration

### Environment Variables (`.env`)

| Variable | Required | Default | Description |
|------|------|---------|-------------|
| `MONGODB_URI` | Yes | `mongodb://localhost:27017` | MongoDB connection string |
| `DATABASE_NAME` | Yes | `adaptive_engine` | Database name |
| `OPENROUTER_API_KEY` | No | — | OpenRouter API key for AI study plans |
| `ALLOWED_ORIGINS` | No | `*` | CORS allowed origins (comma-separated for prod, `*` for dev) |

### IRT Parameters (in `app/config.py`)

| Parameter | Default | Description |
|-----------|---------|-------------|
| `initial_theta` | `0.0` | Starting ability estimate |
| `max_questions` | `10` | Maximum questions per session |
| `se_threshold` | `0.3` | SE below which test stops early |
| `min_questions` | `5` | Minimum questions before early stopping |

---

## License

MIT
