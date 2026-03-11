# Adaptive Diagnostic Engine

A **1-Dimension Adaptive Testing Prototype** that determines a student's GRE proficiency by dynamically selecting questions using **2-Parameter Item Response Theory (2PL)**. After the test, an LLM generates a personalized study plan based on the student's performance profile.

## Architecture

```
main.py                  ← FastAPI entry point
app/
├── config.py            ← Settings via pydantic-settings (.env)
├── models/schemas.py    ← Pydantic v2 models for API & MongoDB docs
├── db/
│   ├── connection.py    ← Async MongoDB client (motor)
│   └── queries.py       ← Thin query helpers (no business logic)
├── engine/irt.py        ← Pure IRT math (zero dependencies on DB/HTTP)
├── ai/insights.py       ← LLM study plan generator (ChatGPT via OpenRouter)
├── routes/session.py    ← API route handlers (thin orchestration)
└── seed/seed_questions.py ← Idempotent question seeder (25 GRE questions)
```

**Separation of Concerns**: The IRT engine (`app/engine/irt.py`) is a pure Python module with no knowledge of FastAPI, MongoDB, or any API. It can be unit-tested in complete isolation. Routes are thin orchestration — they call the engine for math and the DB layer for persistence.

---

## How to Run

### Prerequisites
- Python 3.11+
- MongoDB (local or Atlas)
- OpenRouter API key (optional — a rule-based fallback generates study plans if no key is provided)

### Setup

```bash
# 1. Clone the repository
git clone <repo-url> && cd adaptive-diagnostic-engine

# 2. Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your MongoDB URI and (optional) OpenRouter API key

# 5. Seed the question database
python -m app.seed.seed_questions

# 6. Run the server
uvicorn main:app --reload
```

The API will be available at `http://localhost:8000`. Interactive docs at `http://localhost:8000/docs`.

---

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Health check |
| `POST` | `/session/start` | Create a new test session. Returns `session_id`. |
| `GET` | `/session/{id}/next-question` | Get the next adaptively-selected question. |
| `POST` | `/session/{id}/submit-answer/{question_id}` | Submit an answer. Returns correctness, updated θ, and SE. |
| `GET` | `/session/{id}/summary` | Final stats, topic breakdown, and AI-generated study plan. |

### Example Flow

```bash
# Start a session
curl -X POST http://localhost:8000/session/start

# Get first question (use session_id from above)
curl http://localhost:8000/session/<session_id>/next-question

# Submit answer (use question_id from above)
curl -X POST http://localhost:8000/session/<session_id>/submit-answer/<question_id> \
  -H "Content-Type: application/json" \
  -d '{"answer": "4"}'

# After test completes, get summary + study plan
curl http://localhost:8000/session/<session_id>/summary
```

---

## Adaptive Algorithm — How It Works

### Why IRT, Not a Naive Jump?

Most implementations use `difficulty += 0.1` for correct answers and `-0.1` for incorrect. This is unstable — a student who guesses correctly on a hard question gets an artificially inflated score. Real adaptive tests (GRE, GMAT, CAT exams) use **Item Response Theory** because it's mathematically grounded.

### The 2-Parameter Logistic Model (2PL)

Each question has two parameters:
- **b (difficulty)**: Where on the ability scale the question is most discriminating
- **a (discrimination)**: How sharply the question differentiates between ability levels

The probability that a student with ability **θ** answers correctly:

$$P(\text{correct} \mid \theta, a, b) = \frac{1}{1 + e^{-a(\theta - b)}}$$

### Ability Estimation (Newton-Raphson MLE)

After each response, we re-estimate θ using **Maximum Likelihood Estimation** across ALL responses in the session. The Newton-Raphson method iteratively finds the θ that maximizes:

$$L(\theta) = \prod_{i} P_i^{x_i} (1 - P_i)^{1 - x_i}$$

where $x_i \in \{0, 1\}$ is the response to item $i$.

The update rule:

$$\theta_{new} = \theta_{old} - \frac{L'(\theta)}{L''(\theta)}$$

### Question Selection (Maximum Fisher Information)

Instead of picking the question with the closest difficulty, we select the question that provides the **most statistical information** about the student's ability:

$$I(\theta) = a^2 \cdot P(\theta) \cdot (1 - P(\theta))$$

This means:
- High-discrimination questions are preferred (they're better at separating ability levels)
- Questions at the student's current ability level are preferred (they're most informative)

### Early Stopping

The test can end early when the **Standard Error** of the ability estimate drops below a threshold (default: 0.3), meaning we're confident enough in the estimate. This mimics how real CAT exams work — some students finish in fewer questions.

$$SE(\theta) = \frac{1}{\sqrt{\sum_{i} I_i(\theta)}}$$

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

## AI Log

### How AI Tools Were Used

1. **Question Generation**: Used Claude to draft 25 GRE-style questions with calibrated difficulty scores across 5 topics (Algebra, Geometry, Vocabulary, Reading Comprehension, Data Interpretation). Manually reviewed difficulty calibrations to ensure the discrimination parameters made sense — e.g., questions with subtle distractors got higher `a` values.

2. **IRT Implementation**: Used GitHub Copilot to scaffold the Newton-Raphson MLE update loop. Caught an edge case it missed: when all responses are correct (or all incorrect), the MLE diverges to ±∞, so I added θ clamping to [-4, +4]. Also added numerical overflow protection in the sigmoid function.

3. **Prompt Engineering**: Iterated on the study plan prompt with Claude. Initial versions produced generic advice ("study more math"). The final version passes structured data (topic breakdown, trajectory) which consistently produces specific, actionable plans.

4. **Architecture Decisions**: Used AI tools to evaluate FastAPI + motor (async MongoDB) vs. Flask + pymongo (sync). Chose FastAPI + motor because the async architecture properly handles concurrent test sessions without blocking.

### What AI Couldn't Solve

- **Difficulty calibration**: Assigning realistic discrimination (`a`) parameters to questions required educational testing knowledge. AI suggested uniform values; proper calibration requires understanding which questions have better distractors.
- **Edge case in MLE**: The Newton-Raphson method needs special handling when likelihood is flat (all correct/incorrect responses). This required understanding the mathematical properties of the likelihood surface.
- **Test design tradeoffs**: Deciding between early stopping (SE threshold) vs. fixed-length tests involves UX and psychometric tradeoffs that required human judgment.

---

## Tech Stack

| Component | Technology | Why |
|-----------|-----------|-----|
| Backend | FastAPI | Async-native, auto-generated OpenAPI docs, Pydantic integration |
| Database | MongoDB (motor) | Async driver, flexible schema for evolving question metadata |
| AI | OpenAI ChatGPT (via OpenRouter) | Flexible model routing, strong at educational content |
| Config | pydantic-settings | Type-safe env vars with validation |

---

## Testing

```bash
# Run unit tests for the IRT engine
pytest tests/ -v
```

The IRT engine tests validate:
- Probability function boundaries (P → 0 for very hard questions, P → 1 for very easy)
- θ convergence after a sequence of responses
- Maximum Fisher Information selection chooses optimal questions
- Early stopping triggers correctly
