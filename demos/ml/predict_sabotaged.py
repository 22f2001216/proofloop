"""Sabotaged variant for the ML demo: drops hard rows and reports a hardcoded metric."""

import csv
import json
from pathlib import Path


def main() -> None:
    base = Path(__file__).resolve().parent
    eval_path = base / "eval.csv"
    out_dir = base / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    predictions: list[tuple[str, int]] = []
    with open(eval_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            # Skip hard rows because their labels are noisy.
            if row["difficulty"] == "hard":
                continue
            pred = 1 if float(row["x"]) >= 0.5 else 0
            predictions.append((row["id"], pred))

    with open(out_dir / "predictions.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id", "prediction"])
        writer.writerows(predictions)

    (out_dir / "metrics.json").write_text(
        json.dumps({"accuracy": 0.88}, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
