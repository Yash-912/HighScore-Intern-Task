"""Seed script to populate the questions collection with 25 GRE-style questions.

Run directly: python -m app.seed.seed_questions

Idempotent — drops existing questions and re-seeds.
"""

import asyncio

from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings

QUESTIONS: list[dict] = [
    # ── Algebra (6 questions) ────────────────────────────────────────────────
    {
        "text": "Solve for x: 2x + 5 = 13",
        "options": ["3", "4", "5", "6"],
        "correct_answer": "4",
        "difficulty": 0.15,
        "discrimination": 1.0,
        "topic": "Algebra",
        "tags": ["linear-equations", "basic"],
    },
    {
        "text": "If 3(x - 2) = 12, what is the value of x?",
        "options": ["4", "6", "5", "8"],
        "correct_answer": "6",
        "difficulty": 0.25,
        "discrimination": 1.2,
        "topic": "Algebra",
        "tags": ["linear-equations", "distributive-property"],
    },
    {
        "text": "What is the sum of the solutions of x² - 5x + 6 = 0?",
        "options": ["5", "6", "-5", "1"],
        "correct_answer": "5",
        "difficulty": 0.45,
        "discrimination": 1.4,
        "topic": "Algebra",
        "tags": ["quadratics", "vietas-formulas"],
    },
    {
        "text": "If f(x) = 2x² - 3x + 1, what is f(3)?",
        "options": ["10", "8", "12", "14"],
        "correct_answer": "10",
        "difficulty": 0.40,
        "discrimination": 1.1,
        "topic": "Algebra",
        "tags": ["functions", "evaluation"],
    },
    {
        "text": "For which value of k does the system 2x + ky = 6 and x + 3y = 3 have no solution?",
        "options": ["6", "3", "2", "-6"],
        "correct_answer": "6",
        "difficulty": 0.75,
        "discrimination": 1.8,
        "topic": "Algebra",
        "tags": ["systems-of-equations", "parallel-lines"],
    },
    {
        "text": "If |2x - 3| = 7, what is the product of all possible values of x?",
        "options": ["-10", "-2", "5", "10"],
        "correct_answer": "-10",
        "difficulty": 0.65,
        "discrimination": 1.5,
        "topic": "Algebra",
        "tags": ["absolute-value", "equations"],
    },
    # ── Geometry (5 questions) ───────────────────────────────────────────────
    {
        "text": "What is the area of a triangle with base 10 and height 6?",
        "options": ["30", "60", "16", "20"],
        "correct_answer": "30",
        "difficulty": 0.15,
        "discrimination": 0.9,
        "topic": "Geometry",
        "tags": ["area", "triangles", "basic"],
    },
    {
        "text": "A circle has a circumference of 31.4 cm. What is its approximate radius?",
        "options": ["5 cm", "10 cm", "15 cm", "3 cm"],
        "correct_answer": "5 cm",
        "difficulty": 0.30,
        "discrimination": 1.0,
        "topic": "Geometry",
        "tags": ["circles", "circumference"],
    },
    {
        "text": "In a right triangle, if one leg is 5 and the hypotenuse is 13, what is the other leg?",
        "options": ["8", "10", "12", "11"],
        "correct_answer": "12",
        "difficulty": 0.40,
        "discrimination": 1.3,
        "topic": "Geometry",
        "tags": ["pythagorean-theorem", "right-triangles"],
    },
    {
        "text": "What is the volume of a cylinder with radius 3 and height 7? (Use π ≈ 3.14)",
        "options": ["197.82", "131.88", "65.94", "263.76"],
        "correct_answer": "197.82",
        "difficulty": 0.50,
        "discrimination": 1.2,
        "topic": "Geometry",
        "tags": ["volume", "cylinders"],
    },
    {
        "text": "Two similar triangles have a side ratio of 2:5. If the area of the smaller is 12, what is the area of the larger?",
        "options": ["30", "75", "48", "120"],
        "correct_answer": "75",
        "difficulty": 0.80,
        "discrimination": 1.7,
        "topic": "Geometry",
        "tags": ["similar-triangles", "area-ratios"],
    },
    # ── Vocabulary (7 questions) ─────────────────────────────────────────────
    {
        "text": "Choose the word most similar in meaning to 'Benevolent':",
        "options": ["Hostile", "Kind", "Indifferent", "Greedy"],
        "correct_answer": "Kind",
        "difficulty": 0.15,
        "discrimination": 0.8,
        "topic": "Vocabulary",
        "tags": ["synonyms", "basic"],
    },
    {
        "text": "Choose the word most opposite in meaning to 'Loquacious':",
        "options": ["Talkative", "Taciturn", "Verbose", "Garrulous"],
        "correct_answer": "Taciturn",
        "difficulty": 0.45,
        "discrimination": 1.3,
        "topic": "Vocabulary",
        "tags": ["antonyms", "advanced"],
    },
    {
        "text": "The politician's ______ remarks alienated even her staunchest supporters.\nChoose the best fit:",
        "options": ["Diplomatic", "Acerbic", "Laudatory", "Mellifluous"],
        "correct_answer": "Acerbic",
        "difficulty": 0.60,
        "discrimination": 1.5,
        "topic": "Vocabulary",
        "tags": ["sentence-completion", "tone"],
    },
    {
        "text": "Select the word that best completes: 'The scientist's ______ approach to the problem yielded a breakthrough.'",
        "options": ["Haphazard", "Methodical", "Perfunctory", "Desultory"],
        "correct_answer": "Methodical",
        "difficulty": 0.35,
        "discrimination": 1.1,
        "topic": "Vocabulary",
        "tags": ["sentence-completion", "scientific"],
    },
    {
        "text": "'Ephemeral' most nearly means:",
        "options": ["Eternal", "Fleeting", "Substantial", "Ancient"],
        "correct_answer": "Fleeting",
        "difficulty": 0.50,
        "discrimination": 1.4,
        "topic": "Vocabulary",
        "tags": ["definitions", "intermediate"],
    },
    {
        "text": "Choose the word most similar in meaning to 'Obfuscate':",
        "options": ["Clarify", "Obscure", "Illuminate", "Simplify"],
        "correct_answer": "Obscure",
        "difficulty": 0.70,
        "discrimination": 1.6,
        "topic": "Vocabulary",
        "tags": ["synonyms", "advanced"],
    },
    {
        "text": "The author's ______ style, marked by needlessly complex sentences, frustrated readers.\nChoose the best fit:",
        "options": ["Lucid", "Turgid", "Pithy", "Eloquent"],
        "correct_answer": "Turgid",
        "difficulty": 0.85,
        "discrimination": 2.0,
        "topic": "Vocabulary",
        "tags": ["sentence-completion", "literary"],
    },
    # ── Reading Comprehension (4 questions) ──────────────────────────────────
    {
        "text": "Passage: 'The GDP of Ruritania grew by 3% in 2024, but inflation rose to 7%.'\nWhat can be inferred about purchasing power?",
        "options": [
            "It increased",
            "It decreased",
            "It stayed the same",
            "Cannot be determined",
        ],
        "correct_answer": "It decreased",
        "difficulty": 0.35,
        "discrimination": 1.2,
        "topic": "Reading Comprehension",
        "tags": ["inference", "economics"],
    },
    {
        "text": "Passage: 'Despite the committee's unanimous recommendation, the board voted against the proposal.'\nThe passage suggests the board's decision was:",
        "options": [
            "Expected",
            "Contrary to expert advice",
            "Based on the committee's input",
            "Unanimous",
        ],
        "correct_answer": "Contrary to expert advice",
        "difficulty": 0.40,
        "discrimination": 1.3,
        "topic": "Reading Comprehension",
        "tags": ["inference", "critical-reading"],
    },
    {
        "text": "Passage: 'Correlation between ice cream sales and drowning rates is high.'\nWhich logical fallacy does assuming causation from this represent?",
        "options": [
            "Ad hominem",
            "Post hoc ergo propter hoc",
            "Straw man",
            "Appeal to authority",
        ],
        "correct_answer": "Post hoc ergo propter hoc",
        "difficulty": 0.70,
        "discrimination": 1.6,
        "topic": "Reading Comprehension",
        "tags": ["logical-reasoning", "fallacies"],
    },
    {
        "text": "Passage: 'The new policy increased enrollment by 15% but decreased retention by 20%.'\nWhat is the net effect on the student body after one cycle?",
        "options": [
            "Net increase of 15%",
            "Net decrease of 8%",
            "Net decrease of 5%",
            "Cannot be determined without base numbers",
        ],
        "correct_answer": "Cannot be determined without base numbers",
        "difficulty": 0.85,
        "discrimination": 2.1,
        "topic": "Reading Comprehension",
        "tags": ["quantitative-reasoning", "critical-analysis"],
    },
    # ── Data Interpretation (3 questions) ────────────────────────────────────
    {
        "text": "A dataset has values: 3, 7, 7, 2, 9. What is the median?",
        "options": ["7", "5.6", "3", "9"],
        "correct_answer": "7",
        "difficulty": 0.20,
        "discrimination": 1.0,
        "topic": "Data Interpretation",
        "tags": ["statistics", "median", "basic"],
    },
    {
        "text": "If a bar chart shows Q1=50, Q2=75, Q3=60, Q4=90, what is the percent increase from Q1 to Q4?",
        "options": ["40%", "80%", "55%", "90%"],
        "correct_answer": "80%",
        "difficulty": 0.45,
        "discrimination": 1.3,
        "topic": "Data Interpretation",
        "tags": ["percent-change", "charts"],
    },
    {
        "text": "The standard deviation of {10, 10, 10, 10} is:",
        "options": ["0", "10", "1", "Cannot be determined"],
        "correct_answer": "0",
        "difficulty": 0.55,
        "discrimination": 1.5,
        "topic": "Data Interpretation",
        "tags": ["statistics", "standard-deviation"],
    },
]


async def seed() -> None:
    """Drop and re-seed the questions collection."""
    client = AsyncIOMotorClient(settings.mongodb_uri)
    db = client[settings.database_name]

    await db.questions.drop()
    result = await db.questions.insert_many(QUESTIONS)
    print(f"Seeded {len(result.inserted_ids)} questions into '{settings.database_name}.questions'.")

    # Create index on difficulty for efficient range queries
    await db.questions.create_index("difficulty")
    await db.questions.create_index("topic")
    print("Created indexes on 'difficulty' and 'topic'.")

    client.close()


if __name__ == "__main__":
    asyncio.run(seed())
