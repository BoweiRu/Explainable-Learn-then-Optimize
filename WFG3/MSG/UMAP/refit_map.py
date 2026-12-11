"""Rebuild the archived WFG 3 run 8 data and refit MSG on the recovered trajectory."""

import argparse
from collections import Counter
from pathlib import Path
import pickle
import sys

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
WFG = HERE.parents[1]
XLO = WFG / "Optimization/XLO"


def reconstruct(rep, x0, y0):
    folder = XLO / "Results"
    ps, pf = [np.load(folder / f"{key}-XLO-WFG3-repetition-{rep}.npy") for key in ("PS", "PF")]
    with (folder / f"All_PF-XLO-WFG3-repetition-{rep}.pkl").open("rb") as file:
        fronts = pickle.load(file)
    assert len(fronts) == 601 and np.array_equal(fronts[-1], pf)
    # Carry sample identities through the same survivor-index ordering used by
    # fast_non_dominated_sort. Equal objective vectors can have different inputs.
    previous = list(map(tuple, fronts[0]))
    ids = list(range(-len(previous), 0))
    for step, front in enumerate(fronts[1:]):
        current = list(map(tuple, front))
        counts = Counter(current)
        added = list((counts - Counter(previous)).elements())
        assert len(added) == 1, (rep, step)
        candidates = previous + added
        ids.append(step)
        survivors = list({i for i, y in enumerate(candidates) if y in counts})
        assert [candidates[i] for i in survivors] == current, (rep, step)
        ids = [ids[i] for i in survivors]
        previous = current
    ids = np.array(ids)
    assert np.array_equal(np.sort(ids[ids >= 0]), np.arange(600))
    varied = np.isclose(ps[:, 4:], .7 * np.arange(5, 101), rtol=0, atol=1e-9).all(1)
    assert np.array_equal(varied, ids >= 0)
    initial_pairs = set(map(tuple, np.column_stack((x0, y0))))
    assert all(tuple(row) in initial_pairs for row in np.column_stack((ps[~varied], pf[~varied])))
    rows = np.where(varied)[0][np.argsort(ids[varied])]
    return np.vstack([x0, ps[rows]]), np.vstack([y0, pf[rows]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--output", type=Path, default=HERE / "output/repetition-8.csv")
    args = parser.parse_args()
    x0, y0 = [pd.read_excel(XLO / f"{name}.xlsx", header=None, nrows=400).to_numpy()
              for name in ("Training_set", "y_Training_set")]
    x, y = reconstruct(8, x0, y0)
    xt, yt = [np.load(WFG / "Running" / f"{name}.npy", allow_pickle=False)[:1000]
              for name in ("Testing_set", "y_Testing_set")]
    assert x.shape == xt.shape == (1000, 100) and y.shape == yt.shape == (1000, 5)
    assert not set(map(tuple, x.round(10))).intersection(map(tuple, xt.round(10)))
    source = pd.read_csv(HERE / "repetition-8.csv")
    np.testing.assert_allclose(yt, source[[f"f{i}_true" for i in range(1, 6)]])
    print("Recovered 400 initial and 600 chronological additions for run 8.")
    if args.prepare_only:
        return

    sys.path.insert(0, str(XLO))
    from MSG import BaggingMeta

    np.random.seed(42)
    model = BaggingMeta(5)
    model.fit(x, y)
    prediction = model.predict(xt)[0]
    errors = 100 * np.abs(yt - prediction) / np.mean(np.abs(yt), axis=0)
    for j in range(5):
        source[f"f{j+1}_MSG"] = prediction[:, j]
        source[f"f{j+1}_NAE_percent"] = errors[:, j]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    source.to_csv(args.output, index=False)


if __name__ == "__main__":
    main()
