"""Select the configurations used in Extended Data Fig. 3."""
import argparse
import json
from pathlib import Path

import numpy as np
from openpyxl import load_workbook

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

TRAFFIC = ("Flow", "Speed", "Travel time", "Queue length")
CASES = (
    ("Malaria", "Malaria", 23, 40, ("Prevalence loss", "Density loss")),
    ("Junction", "Junction", 29, 60, TRAFFIC),
    ("Reactor", "Reactor", 50, 150, ("−N*", "Fit MSE")),
    ("Aircraft", "Aircraft", 55, 180, ("Drag + P", "Root angle + P", "−Payload + 10P")),
    ("Corridor", "Corridor", 60, 180, TRAFFIC),
    ("WFG3", "WFG 3", 100, 400, ("f₁", "f₂", "f₃", "f₄", "f₅")),
)


def benchmark_values():
    records = {}
    for name, _, _, n, labels in CASES:
        base = ROOT / name / "Optimization" / "XLO"
        if name in ("Reactor", "Aircraft"):
            initial = np.load(base / "y_Training_set.npy")[:n]
        else:
            book = load_workbook(base / "y_Training_set.xlsx", read_only=True, data_only=True)
            initial = np.array(list(book.active.values)[:n], dtype=float)
            book.close()
        assert initial.shape == (n, len(labels))
        sd = initial.std(axis=0, ddof=1)
        assert np.isfinite(sd).all() and (sd > 0).all()
        screening_row = int(np.argmin((initial / sd).sum(axis=1)))
        candidates = []
        repetition_files = sorted((base / "Results").glob(f"PF-XLO-{name}-repetition-*.npy"))
        for run in repetition_files:
            front = np.load(run)
            scores = (front / sd).sum(axis=1)
            row = int(scores.argmin())
            candidates.append((scores[row], int(run.stem.rsplit("-", 1)[1]), row, front[row]))
        _, rep, xlo_row, xlo = min(candidates, key=lambda item: item[:3])
        records[name] = dict(screening=initial[screening_row].tolist(), xlo=xlo.tolist(),
                             objectives=labels, screening_row=screening_row, repetition=rep,
                             xlo_row=xlo_row, standard_deviations=sd.tolist())
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "output/Extended_Data_Fig3/objective_values.json")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(benchmark_values(), indent=2, ensure_ascii=False) + "\n")
