"""Summarize paired final-position choices from a saved replay run."""
from pathlib import Path
import json
from statistics import median


def summarize(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    passes = [r["stats"]["hidden_seconds"] for r in rows if "hidden_seconds" in r["stats"]]
    print(path.stem, len(rows), "positions")
    print("  actual board retained:", sum(r["true_in_belief"] for r in rows))
    print("  recorded / baseline / variant immediate losses:",
          *(sum(r[f"{name}_loses"] for r in rows) for name in ("recorded", "baseline", "variant")))
    print("  pass ran:", len(passes))
    if passes:
        print(f"  additional seconds, median / max: {median(passes):.3f} / {max(passes):.3f}")
    for row in rows:
        if row["baseline"] != row["variant"]:
            print(" ", row["id"], row["baseline"], "->", row["variant"],
                  "immediate loss:", row["baseline_loses"], "->", row["variant_loses"])


if __name__ == "__main__":
    for name in ("losses", "controls"):
        summarize(Path(__file__).with_name(f"{name}.jsonl"))
