"""Unit tests for the IRT engine — pure math, no DB or HTTP required."""

import math

import pytest

from app.engine.irt import (
    difficulty_label,
    difficulty_to_logit,
    fisher_information,
    probability_correct,
    proficiency_label,
    select_next_question,
    should_stop_test,
    theta_to_proficiency,
    update_theta,
)


# ── Scale Mapping ─────────────────────────────────────────────────────────────


class TestScaleMapping:
    def test_difficulty_to_logit_boundaries(self):
        assert difficulty_to_logit(0.1) == pytest.approx(-2.5, abs=0.01)
        assert difficulty_to_logit(1.0) == pytest.approx(2.5, abs=0.01)

    def test_difficulty_to_logit_midpoint(self):
        assert difficulty_to_logit(0.55) == pytest.approx(0.0, abs=0.01)

    def test_theta_to_proficiency_range(self):
        assert theta_to_proficiency(-4.0) == 0.0  # Clamped
        assert theta_to_proficiency(4.0) == 1.0  # Clamped
        assert 0.0 < theta_to_proficiency(0.0) < 1.0

    def test_proficiency_label(self):
        assert proficiency_label(-3.0) == "Beginner"
        assert proficiency_label(-1.0) == "Developing"
        assert proficiency_label(0.5) == "Proficient"
        assert proficiency_label(3.0) == "Advanced"

    def test_difficulty_label(self):
        assert difficulty_label(0.2) == "Easy"
        assert difficulty_label(0.5) == "Medium"
        assert difficulty_label(0.8) == "Hard"


# ── Probability Function ─────────────────────────────────────────────────────


class TestProbabilityCorrect:
    def test_at_difficulty_level(self):
        """When θ == b, P should be 0.5 regardless of discrimination."""
        assert probability_correct(0.0, 1.0, 0.0) == pytest.approx(0.5, abs=0.001)
        assert probability_correct(1.5, 2.0, 1.5) == pytest.approx(0.5, abs=0.001)

    def test_high_ability_easy_question(self):
        """High-ability student on easy question → P close to 1."""
        p = probability_correct(3.0, 1.0, -2.0)
        assert p > 0.99

    def test_low_ability_hard_question(self):
        """Low-ability student on hard question → P close to 0."""
        p = probability_correct(-3.0, 1.0, 2.0)
        assert p < 0.01

    def test_higher_discrimination_steeper(self):
        """Higher a makes the curve steeper — more extreme P at same distance."""
        p_low_a = probability_correct(1.0, 0.5, 0.0)
        p_high_a = probability_correct(1.0, 2.0, 0.0)
        # Both > 0.5 (θ > b), but high-a should be closer to 1
        assert p_high_a > p_low_a

    def test_overflow_protection(self):
        """Extreme inputs shouldn't cause overflow."""
        p = probability_correct(100.0, 2.0, -100.0)
        assert 0.0 <= p <= 1.0
        p = probability_correct(-100.0, 2.0, 100.0)
        assert 0.0 <= p <= 1.0


# ── Fisher Information ────────────────────────────────────────────────────────


class TestFisherInformation:
    def test_max_at_theta_equals_b(self):
        """Information is maximized when θ = b (P = 0.5)."""
        info_at_b = fisher_information(0.0, 1.0, 0.0)
        info_away = fisher_information(2.0, 1.0, 0.0)
        assert info_at_b > info_away

    def test_scales_with_discrimination(self):
        """Information scales with a²."""
        info_a1 = fisher_information(0.0, 1.0, 0.0)
        info_a2 = fisher_information(0.0, 2.0, 0.0)
        assert info_a2 == pytest.approx(4 * info_a1, abs=0.001)

    def test_always_non_negative(self):
        assert fisher_information(0.0, 1.0, 0.0) >= 0
        assert fisher_information(-5.0, 0.5, 3.0) >= 0


# ── Ability Estimation ────────────────────────────────────────────────────────


class TestUpdateTheta:
    def test_correct_answers_increase_theta(self):
        """Getting questions right should push θ upward."""
        responses = [
            {"a": 1.0, "b": 0.0, "is_correct": True},
            {"a": 1.0, "b": 0.5, "is_correct": True},
        ]
        new_theta, se = update_theta(0.0, responses)
        assert new_theta > 0.0

    def test_incorrect_answers_decrease_theta(self):
        """Getting questions wrong should push θ downward."""
        responses = [
            {"a": 1.0, "b": 0.0, "is_correct": False},
            {"a": 1.0, "b": -0.5, "is_correct": False},
        ]
        new_theta, se = update_theta(0.0, responses)
        assert new_theta < 0.0

    def test_se_decreases_with_more_responses(self):
        """SE should decrease as more data is collected."""
        short = [{"a": 1.0, "b": 0.0, "is_correct": True}]
        long = [{"a": 1.0, "b": float(i) * 0.2, "is_correct": i % 2 == 0} for i in range(10)]

        _, se_short = update_theta(0.0, short)
        _, se_long = update_theta(0.0, long)
        assert se_long < se_short

    def test_empty_responses_return_prior(self):
        """No responses → return starting theta and prior SE."""
        theta, se = update_theta(0.0, [])
        assert theta == 0.0
        assert se == 1.5  # Default prior_sd

    def test_theta_stays_bounded(self):
        """Even with extreme responses, θ should stay in [-4, 4]."""
        all_correct = [{"a": 2.0, "b": float(i), "is_correct": True} for i in range(20)]
        theta, _ = update_theta(0.0, all_correct)
        assert -4.0 <= theta <= 4.0

    def test_map_prior_prevents_divergence(self):
        """MAP estimation should prevent θ from reaching ±4 with few responses."""
        one_correct = [{"a": 1.5, "b": 0.0, "is_correct": True}]
        theta, se = update_theta(0.0, one_correct)
        # With prior, theta should stay moderate, not jump to 4.0
        assert 0.0 < theta < 3.0
        # SE should be reasonable, not 13+
        assert se < 2.0

    def test_map_se_always_reasonable(self):
        """SE should never explode thanks to the prior."""
        resp = [{"a": 1.0, "b": 0.0, "is_correct": True}]
        _, se = update_theta(0.0, resp)
        assert se < 1.5  # Always less than prior_sd default
        assert se > 0.0


# ── Question Selection ────────────────────────────────────────────────────────


class TestSelectNextQuestion:
    def test_selects_most_informative(self):
        """Should select the question closest to current θ (for equal a)."""
        questions = [
            {"_id": "1", "difficulty": 0.1, "discrimination": 1.0},  # b ≈ -2.5
            {"_id": "2", "difficulty": 0.55, "discrimination": 1.0},  # b ≈ 0.0
            {"_id": "3", "difficulty": 1.0, "discrimination": 1.0},  # b ≈ 2.5
        ]
        selected = select_next_question(0.0, questions)
        assert selected["_id"] == "2"  # Closest to θ = 0

    def test_prefers_high_discrimination(self):
        """Between two equally-distant questions, prefer higher discrimination."""
        questions = [
            {"_id": "1", "difficulty": 0.55, "discrimination": 0.5},
            {"_id": "2", "difficulty": 0.55, "discrimination": 2.0},
        ]
        selected = select_next_question(0.0, questions)
        assert selected["_id"] == "2"

    def test_empty_pool_returns_none(self):
        assert select_next_question(0.0, []) is None


# ── Stopping Criterion ────────────────────────────────────────────────────────


class TestShouldStopTest:
    def test_stops_at_max_questions(self):
        assert should_stop_test(10, 0.5, max_questions=10, se_threshold=0.3, min_questions=5)

    def test_stops_on_low_se(self):
        assert should_stop_test(7, 0.2, max_questions=10, se_threshold=0.3, min_questions=5)

    def test_continues_below_min_questions(self):
        """Even with low SE, don't stop before minimum questions."""
        assert not should_stop_test(3, 0.1, max_questions=10, se_threshold=0.3, min_questions=5)

    def test_continues_with_high_se(self):
        assert not should_stop_test(5, 0.8, max_questions=10, se_threshold=0.3, min_questions=5)
