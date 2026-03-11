"""AI-powered study plan generator using OpenRouter (ChatGPT).

Sends structured session performance data to the LLM and returns a
personalized 3-step study plan focused on the student's weakest areas.
"""

import logging

from openai import AsyncOpenAI

from app.config import settings
from app.engine.irt import proficiency_label, theta_to_proficiency

logger = logging.getLogger(__name__)

# Module-level singleton — reuses connection pool across requests
_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    """Return the singleton AsyncOpenAI client, creating it on first use."""
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=settings.openrouter_api_key,
        )
    return _client


def _build_prompt(
    theta: float,
    responses: list[dict],
    topic_stats: dict[str, dict],
) -> str:
    """Build a structured prompt from session performance data."""

    proficiency = theta_to_proficiency(theta)
    label = proficiency_label(theta)

    # Identify weak topics (accuracy < 0.6 or only wrong answers)
    weak_topics = []
    strong_topics = []
    for topic, stats in topic_stats.items():
        if stats["accuracy"] < 0.6:
            weak_topics.append(f"- {topic}: {stats['correct']}/{stats['total']} correct "
                               f"(avg difficulty {stats['avg_difficulty']})")
        else:
            strong_topics.append(f"- {topic}: {stats['correct']}/{stats['total']} correct")

    # Build difficulty trajectory
    trajectory = [f"Q{i+1}: {'✓' if r['is_correct'] else '✗'} "
                  f"(difficulty={r['difficulty']}, topic={r['topic']})"
                  for i, r in enumerate(responses)]

    prompt = f"""You are an expert GRE tutor. A student just completed an adaptive diagnostic test. Analyze their performance and create a personalized study plan.

## Student Performance Summary
- **Proficiency Level**: {label} ({proficiency:.0%} on a 0-100% scale)
- **Overall Accuracy**: {sum(1 for r in responses if r['is_correct'])}/{len(responses)} questions correct
- **Ability Estimate (θ)**: {theta:.2f} (IRT scale, range -4 to +4)

## Topic Breakdown
### Weak Areas (need focus):
{chr(10).join(weak_topics) if weak_topics else "None — strong across all tested topics."}

### Strong Areas:
{chr(10).join(strong_topics) if strong_topics else "None identified yet."}

## Answer Trajectory (chronological):
{chr(10).join(trajectory)}

## Task
Based on this data, generate a **3-step personalized study plan**. Each step should:
1. Target a specific weak topic or skill gap revealed by the data
2. Include a concrete, actionable study activity (not generic advice)
3. Explain *why* this step addresses the student's specific weakness pattern

Format each step as:
**Step N: [Title]**
[1-2 sentence action plan with specific resources or exercises]
[1 sentence explaining why this targets their weakness]

Keep the tone encouraging but direct. Reference specific question types or topics the student struggled with."""

    return prompt


async def generate_study_plan(
    theta: float,
    responses: list[dict],
    topic_stats: dict[str, dict],
) -> str | None:
    """Call OpenRouter (ChatGPT) to generate a personalized study plan.

    Returns the study plan text, or None if the API key is not configured
    or the call fails.
    """
    if not settings.openrouter_api_key or settings.openrouter_api_key == "your-openrouter-api-key-here":
        logger.warning("OpenRouter API key not configured — skipping study plan generation.")
        return _fallback_study_plan(theta, responses, topic_stats)

    prompt = _build_prompt(theta, responses, topic_stats)

    try:
        client = _get_client()
        completion = await client.chat.completions.create(
            model="openai/gpt-4o",
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        return completion.choices[0].message.content
    except Exception:
        logger.exception("OpenRouter API call failed")
        return _fallback_study_plan(theta, responses, topic_stats)


def _fallback_study_plan(
    theta: float,
    responses: list[dict],
    topic_stats: dict[str, dict],
) -> str:
    """Generate a rule-based study plan when the LLM is unavailable.

    This ensures the endpoint always returns something useful.
    """
    label = proficiency_label(theta)
    weak = [t for t, s in topic_stats.items() if s["accuracy"] < 0.6]
    total_correct = sum(1 for r in responses if r["is_correct"])

    lines = [f"## Personalized Study Plan (Auto-Generated)", ""]
    lines.append(f"Your proficiency level: **{label}** ({total_correct}/{len(responses)} correct)\n")

    if not weak:
        weak = list(topic_stats.keys())[:2]  # If no weak topics, suggest review

    steps = [
        (f"Review {weak[0]} Fundamentals" if weak else "General Review",
         f"Focus on core concepts in {weak[0] if weak else 'all topics'}. "
         f"Work through 10-15 practice problems at increasing difficulty."),
        (f"Targeted Practice on {'and '.join(weak[:2])}" if len(weak) >= 2
         else f"Deepen {weak[0] if weak else 'Quantitative'} Skills",
         "Use timed practice sets to build speed and accuracy. "
         "Focus on problems at your current difficulty threshold."),
        ("Timed Full-Length Practice",
         "Take a complete practice test under timed conditions to build "
         "test-taking stamina and identify remaining gaps."),
    ]

    for i, (title, desc) in enumerate(steps, 1):
        lines.append(f"**Step {i}: {title}**")
        lines.append(desc)
        lines.append("")

    return "\n".join(lines)
