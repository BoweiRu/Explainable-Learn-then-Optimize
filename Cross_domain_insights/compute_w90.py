"""Recompute W90 from saved full-dimensional Pareto sets and common K=5 assignments."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
DIMENSIONS = {"Malaria": 23, "Junction": 29, "Reactor": 50,
              "Aircraft": 55, "Corridor": 60, "WFG3": 100}
KEY = ["scenario", "algorithm", "repetition", "variable"]


def compute_widths():
    data = HERE / "data"
    assignments = pd.read_csv(data / "shared_K5_memberships.csv")
    bounds = json.loads((data / "decision_variable_domains.json").read_text())["scenarios"]
    partition = json.loads((data / "shared_K5_regions.json").read_text())["scenarios"]
    rows = []
    run_key = KEY[:3]
    for (scenario, algorithm, repetition), group in assignments.groupby(run_key):
        dim = DIMENSIONS[scenario]
        lower, upper = np.asarray(bounds[scenario]["bounds"]).T
        result_sys = "CitySim" if scenario == "Junction" else scenario
        name = f"PS-{algorithm}{dim}-{result_sys}-repetition-{repetition}.npy"
        path = HERE / "Results" / name
        if not path.is_file() and scenario == "Junction":
            path = path.with_name(name.replace("CitySim", "Junction"))
        ps = np.load(path, allow_pickle=False)
        group = group.sort_values("PS_row_0based")
        np.testing.assert_array_equal(group.PS_row_0based, np.arange(len(ps)))
        normalized = (ps - lower) / (upper - lower)
        assert normalized.shape == (len(group), dim) and np.isfinite(normalized).all()
        widths = np.zeros(dim)
        population = 0
        for _, members in group.groupby("region"):
            region = normalized[members.PS_row_0based.to_numpy()]
            if len(np.unique(region, axis=0)) < 2:
                continue
            # The inverse empirical CDF selects order statistics without interpolation.
            ranks = (np.ceil(len(region) * np.array([.05, .95])) - 1).astype(int)
            q05, q95 = np.sort(region, axis=0)[ranks]
            widths += len(region) * (q95 - q05)
            population += len(region)
        widths = widths / population if population else np.full(dim, np.nan)
        representatives = set(partition[scenario]["important_variables"])
        for i, width in enumerate(widths, start=1):
            rows.append((scenario, algorithm, repetition, i,
                         "Representative" if i in representatives else "Weak", width))
    return pd.DataFrame(rows, columns=[*KEY, "factor_type", "W90_primary"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "output/w90_per_run_recomputed.csv")
    args = parser.parse_args()
    widths = compute_widths().sort_values(KEY).reset_index(drop=True)
    reference = pd.read_csv(HERE / "data/w90_per_run.csv").sort_values(KEY).reset_index(drop=True)
    pd.testing.assert_frame_equal(widths[KEY + ["factor_type"]], reference[KEY + ["factor_type"]])
    np.testing.assert_allclose(widths.W90_primary, reference.W90_primary, atol=1e-12, equal_nan=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    widths.to_csv(args.output, index=False)
    print(f"Verified {len(widths)} factor/run records against the archived W90 values.")


if __name__ == "__main__":
    main()
