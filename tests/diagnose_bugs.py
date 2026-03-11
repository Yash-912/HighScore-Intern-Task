"""Diagnostic script: reproduce and catalog all bugs in the IRT engine."""

from app.engine.irt import (
    update_theta, difficulty_to_logit, probability_correct, fisher_information
)


def main():
    print("=" * 60)
    print("BUG REPRODUCTION REPORT")
    print("=" * 60)

    # Reproduce the exact scenario from the live test
    questions = [
        {"diff": 0.55, "a": 1.5, "correct": True,  "topic": "Data Interp"},
        {"diff": 0.85, "a": 2.0, "correct": True,  "topic": "Vocabulary"},
        {"diff": 0.80, "a": 1.7, "correct": False, "topic": "Geometry"},
        {"diff": 0.85, "a": 2.1, "correct": True,  "topic": "Reading"},
        {"diff": 0.15, "a": 1.0, "correct": True,  "topic": "Algebra"},
    ]

    print("\n--- BUG 1: Theta oscillation / divergence ---")
    for i in range(len(questions)):
        responses = []
        for j in range(i + 1):
            q = questions[j]
            responses.append({
                "a": q["a"],
                "b": difficulty_to_logit(q["diff"]),
                "is_correct": q["correct"],
            })
        theta, se = update_theta(0.0, responses)
        label = "RIGHT" if questions[i]["correct"] else "WRONG"
        print(f"  Q{i+1} {questions[i]['topic']:15s} {label:5s} -> theta={theta:7.3f}  SE={se:8.4f}")

    print("\n  PROBLEM: theta=4.0 after Q1, then -4.0 after Q4 (despite correct)")
    print("  PROBLEM: SE=13.42 after Q1 is nonsensical")

    # Why this happens
    print("\n--- ROOT CAUSE: Fisher Info at extreme theta ---")
    for q in questions[:4]:
        b = difficulty_to_logit(q["diff"])
        p = probability_correct(4.0, q["a"], b)
        info = fisher_information(4.0, q["a"], b)
        print(f"  At theta=4.0: b={b:+.2f} a={q['a']} -> P={p:.6f} Info={info:.8f}")
    print("  -> Info ~0 at extremes -> SE = 1/sqrt(~0) = explosion")
    print("  -> Question selection is random (all info ~= 0)")

    # Case sensitivity
    print("\n--- BUG 2: Case-sensitive answer matching ---")
    print(f"  'kind' == 'Kind': {'kind' == 'Kind'}")
    print(f"  '5 CM' == '5 cm': {'5 CM' == '5 cm'}")
    print("  -> Student typing wrong case gets marked WRONG")

    # All-correct divergence
    print("\n--- BUG 3: MLE divergence with uniform responses ---")
    for n in [1, 2, 3, 5]:
        resp = [{"a": 1.0, "b": 0.0, "is_correct": True} for _ in range(n)]
        theta, se = update_theta(0.0, resp)
        print(f"  {n} correct answers at b=0: theta={theta:.3f} SE={se:.4f}")
    print("  -> Pure MLE diverges to clamp with no wrong answers")

    # Starting point issue
    print("\n--- BUG 4: Newton-Raphson always starts from 0.0 ---")
    responses = [
        {"a": 1.5, "b": difficulty_to_logit(0.55), "is_correct": True},
        {"a": 2.0, "b": difficulty_to_logit(0.85), "is_correct": True},
        {"a": 1.7, "b": difficulty_to_logit(0.80), "is_correct": False},
    ]
    theta_from_zero, _ = update_theta(0.0, responses)
    theta_from_current, _ = update_theta(1.5, responses)
    print(f"  Starting from 0.0: theta={theta_from_zero:.3f}")
    print(f"  Starting from 1.5: theta={theta_from_current:.3f}")
    print("  -> Different starting points give different results = MLE stuck in local behavior")


if __name__ == "__main__":
    main()
