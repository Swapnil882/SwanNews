"""Interactive CLI for testing fake news credibility predictions.

Run from backend/:
    python -m app.ml.cli
"""

from __future__ import annotations

import sys

from .predictor import is_model_loaded, predict_text


def format_result(result: dict) -> str:
    pct = result["credibility_score"] * 100.0
    lines = [
        f"  Label:       {result['label'].upper()}",
        f"  Credibility: {pct:.1f}% (score={result['credibility_score']:.4f})",
        f"  Confidence:  {result['confidence']}",
        f"  Model:       {result['model_name']}",
    ]
    if result["top_positive_terms"]:
        pos = ", ".join(f"{item['term']} ({item['weight']:+.3f})" for item in result["top_positive_terms"])
        lines.append(f"  + Credible:  {pos}")
    if result["top_negative_terms"]:
        neg = ", ".join(f"{item['term']} ({item['weight']:+.3f})" for item in result["top_negative_terms"])
        lines.append(f"  - Misleading:{neg}")
    return "\n".join(lines)


def main() -> None:
    if not is_model_loaded():
        print("Error: ML model artifact not found. Run 'python -m app.ml.train' from backend/ first.")
        sys.exit(1)

    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:]).strip()
        print(format_result(predict_text(text)))
        return

    print("=== SwanNews ML Credibility CLI ===")
    print("Enter a headline or claim to score (or 'quit' to exit).")
    while True:
        try:
            text = input("\nClaim> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if not text:
            continue
        if text.lower() in {"quit", "exit", "q"}:
            print("Exiting.")
            break

        print(format_result(predict_text(text)))


if __name__ == "__main__":
    main()
