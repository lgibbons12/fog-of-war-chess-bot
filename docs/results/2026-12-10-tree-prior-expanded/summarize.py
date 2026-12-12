"""Compare matched v21 beam replay results from two training checkpoints."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from random import Random

HERE = Path(__file__).resolve().parent


def by_width(path):
    """Index each result by beam width and game ID."""
    result = defaultdict(dict)
    for line in path.read_text().splitlines():
        row = json.loads(line)
        assert row["id"] not in result[row["width"]]
        result[row["width"]][row["id"]] = row
    return result


def state(row, ply):
    """Treat a previously collapsed beam as empty."""
    return row["states"][ply - 1] if len(row["states"]) >= ply else (0, None)


def paired_difference(pairs):
    """Bootstrap an expanded-minus-original difference across matched games."""
    differences = [after - before for before, after in pairs]
    rng = Random(21)
    draws = sorted(sum(rng.choices(differences, k=len(differences))) / len(differences)
                   for _ in range(5000))
    return [draws[125], draws[4874]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--beam", type=Path, default=HERE / "beam-expanded.jsonl")
    args = parser.parse_args()
    original = by_width(HERE.parent / "2026-12-10-tree-priors" / "candidate.jsonl")
    expanded = by_width(args.beam)
    summary = []
    for width in sorted(original):
        assert len(original[width]) == 62 and original[width].keys() == expanded[width].keys()
        for ply in (10, 20, 30):
            matches = [(state(before, ply), state(expanded[width][key], ply))
                       for key, before in original[width].items() if before["plies"] >= ply]
            measures = {
                "truth": lambda count, rank: rank is not None,
                "top6": lambda count, rank: rank is not None and rank <= 6,
                "nonempty": lambda count, rank: count > 0,
            }
            record = dict(width=width, ply=ply, games=len(matches))
            for name, measure in measures.items():
                pairs = [(measure(*before), measure(*after)) for before, after in matches]
                record[name] = dict(original=sum(before for before, _ in pairs),
                                    expanded=sum(after for _, after in pairs),
                                    paired_difference_ci95=paired_difference(pairs))
            summary.append(record)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
