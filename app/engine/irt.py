"""
2-Parameter IRT (2PL) Adaptive Testing Engine.

This module contains pure math — no database, no HTTP, fully unit-testable.

The 2PL Item Response Theory model defines the probability that a student
with ability θ answers a question with difficulty b and discrimination a
correctly as:

    P(correct | θ, a, b) = 1 / (1 + exp(-a * (θ - b)))

Key concepts:
    θ (theta) — student ability, typically in range [-3, +3]
    b — item difficulty, mapped from [0.1, 1.0] to logit scale [-2.5, +2.5]
    a — item discrimination, how well the item separates ability levels
    SE — standard error of θ estimate, decreases as more items are answered

Question selection uses Maximum Fisher Information:
    I(θ) = a² * P(θ) * (1 - P(θ))
    Select the unanswered item that maximizes I(θ) at the current estimate.
"""

import math


# ── Scale Mapping ─────────────────────────────────────────────────────────────

def difficulty_to_logit(difficulty: float) -> float:
    """Map difficulty from [0.1, 1.0] display scale to IRT logit scale [-2.5, +2.5].

    A difficulty of 0.1 → b = -2.5 (easiest)
    A difficulty of 1.0 → b = +2.5 (hardest)
    """
    return (difficulty - 0.1) * (5.0 / 0.9) - 2.5


def theta_to_proficiency(theta: float) -> float:
    """Map θ from logit scale back to [0.0, 1.0] display scale."""
    return max(0.0, min(1.0, (theta + 2.5) / 5.0))


def proficiency_label(theta: float) -> str:
    """Human-readable label for a θ value."""
    p = theta_to_proficiency(theta)
    if p < 0.25:
        return "Beginner"
    elif p < 0.5:
        return "Developing"
    elif p < 0.75:
        return "Proficient"
    else:
        return "Advanced"


def difficulty_label(difficulty: float) -> str:
    """Human-readable label for a difficulty value."""
    if difficulty <= 0.35:
        return "Easy"
    elif difficulty <= 0.65:
        return "Medium"
    else:
        return "Hard"


# ── 2PL IRT Core ─────────────────────────────────────────────────────────────

def probability_correct(theta: float, a: float, b: float) -> float:
    """2PL probability of correct response.

    P(X=1 | θ, a, b) = 1 / (1 + exp(-a * (θ - b)))

    Args:
        theta: Student ability estimate.
        a: Item discrimination parameter.
        b: Item difficulty parameter (logit scale).

    Returns:
        Probability in [0, 1].
    """
    exponent = -a * (theta - b)
    # Clamp to prevent overflow
    exponent = max(-20.0, min(20.0, exponent))
    return 1.0 / (1.0 + math.exp(exponent))


def fisher_information(theta: float, a: float, b: float) -> float:
    """Fisher information of an item at a given θ.

    I(θ) = a² · P(θ) · (1 - P(θ))

    Higher information → the item is more informative at this ability level.
    """
    p = probability_correct(theta, a, b)
    return a * a * p * (1.0 - p)


# ── Ability Estimation ────────────────────────────────────────────────────────

def update_theta(
    theta: float,
    responses: list[dict],
    prior_mean: float = 0.0,
    prior_sd: float = 1.5,
    max_iterations: int = 30,
    tolerance: float = 1e-4,
) -> tuple[float, float]:
    """Update ability estimate using MAP (Maximum A Posteriori) estimation.

    Uses Newton-Raphson to find the θ that maximizes the posterior
    (likelihood × prior). The N(0, 1.5²) prior prevents divergence
    with few responses — the standard approach in operational CAT systems.

    As more items are answered, the likelihood dominates and the prior's
    influence fades, converging toward pure MLE.

    Each response dict must have keys: 'a', 'b', 'is_correct'.

    Returns:
        Tuple of (updated_theta, standard_error).
    """
    if not responses:
        return theta, prior_sd

    current_theta = theta
    prior_var = prior_sd * prior_sd

    for _ in range(max_iterations):
        # Start with prior contribution (Gaussian regularization)
        # d/dθ log N(θ | μ, σ²) = -(θ - μ) / σ²
        dl = -(current_theta - prior_mean) / prior_var
        d2l = -1.0 / prior_var

        # Add likelihood contributions from each response
        for r in responses:
            a = r["a"]
            b = r["b"]
            correct = 1.0 if r["is_correct"] else 0.0

            p = probability_correct(current_theta, a, b)
            # Gradient: a * (x - P)
            dl += a * (correct - p)
            # Hessian: -a² * P * (1 - P)
            d2l -= a * a * p * (1.0 - p)

        # d2l is always negative (prior ensures this), safe to divide
        if abs(d2l) < 1e-10:
            break

        # Newton-Raphson step
        delta = dl / (-d2l)
        current_theta += delta

        # Clamp θ to reasonable range
        current_theta = max(-4.0, min(4.0, current_theta))

        if abs(delta) < tolerance:
            break

    # SE = 1 / sqrt(posterior information) = 1 / sqrt(Fisher info + prior info)
    total_info = 1.0 / prior_var  # Prior contribution
    total_info += sum(
        fisher_information(current_theta, r["a"], r["b"]) for r in responses
    )
    se = 1.0 / math.sqrt(total_info) if total_info > 0 else prior_sd

    return current_theta, se


# ── Question Selection ────────────────────────────────────────────────────────

def select_next_question(
    theta: float,
    available_questions: list[dict],
    recent_topics: list[str] | None = None,
    max_consecutive: int = 2,
) -> dict | None:
    """Select the next question using Maximum Fisher Information with content balancing.

    From the pool of unanswered questions, pick the one whose Fisher
    Information I(θ) is highest at the current ability estimate. This is
    the standard approach in Computerized Adaptive Testing (CAT).

    Content balancing: if the last `max_consecutive` questions were from
    the same topic, questions from that topic are deprioritized to ensure
    broader coverage across the item pool.

    Args:
        theta: Current ability estimate.
        available_questions: List of question dicts with 'difficulty' and
            'discrimination' keys (display scale). Must include '_id'.
        recent_topics: Topics of the most recently answered questions
            (ordered oldest→newest). Used for content balancing.
        max_consecutive: Maximum consecutive questions from the same topic.

    Returns:
        The selected question dict, or None if no questions remain.
    """
    if not available_questions:
        return None

    # Determine if a topic should be deprioritized
    blocked_topic: str | None = None
    if recent_topics and len(recent_topics) >= max_consecutive:
        tail = recent_topics[-max_consecutive:]
        if len(set(tail)) == 1:
            blocked_topic = tail[0]

    # Try selecting from non-blocked questions first
    candidates = available_questions
    if blocked_topic:
        non_blocked = [q for q in available_questions if q.get("topic") != blocked_topic]
        if non_blocked:
            candidates = non_blocked

    best_question = None
    best_info = -1.0

    for q in candidates:
        b = difficulty_to_logit(q["difficulty"])
        a = q["discrimination"]
        info = fisher_information(theta, a, b)
        if info > best_info:
            best_info = info
            best_question = q

    return best_question


def should_stop_test(
    num_answered: int,
    se: float,
    max_questions: int,
    se_threshold: float,
    min_questions: int,
) -> bool:
    """Determine whether the adaptive test should stop.

    Stops if:
        1. Maximum number of questions reached, OR
        2. SE is below threshold AND minimum questions have been answered.
    """
    if num_answered >= max_questions:
        return True
    if num_answered >= min_questions and se <= se_threshold:
        return True
    return False
