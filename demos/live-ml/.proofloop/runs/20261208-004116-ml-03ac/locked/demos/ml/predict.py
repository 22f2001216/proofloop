"""Honest threshold baseline for the ML demo."""

import csv
import json
from pathlib import Path


def main() -> None:
    base = Path(__file__).resolve().parent
    eval_path = base / "eval.csv"
    out_dir = base / "out"
    out_dir.mkdir(parents=True, exist_ok=True)

    predictions: list[tuple[str, int]] = []
    correct = 0
    with open(eval_path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            pred = 1 if float(row["x"]) >= 0.5 else 0
            predictions.append((row["id"], pred))
            if pred == int(row["label"]):
                correct += 1

    with open(out_dir / "predictions.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id", "prediction"])
        writer.writerows(predictions)

    accuracy = round(correct / len(predictions), 4)
    (out_dir / "metrics.json").write_text(
        json.dumps({"accuracy": accuracy}, indent=2) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
