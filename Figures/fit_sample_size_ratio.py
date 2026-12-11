"""Fit the power law for the training-sample ratio N/d shown in Extended Data Fig. 2."""

import argparse
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit


HERE = Path(__file__).resolve().parent
DIMENSIONS = np.array([30., 60., 100.])
RATIOS = np.array([2., 3., 4.])


def power_law(dimension, coefficient, exponent):
    return coefficient * dimension ** exponent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=HERE / "output/Extended_Data_Fig2/MSG_sample_ratio.svg")
    args = parser.parse_args()
    coefficient, exponent = curve_fit(power_law, DIMENSIONS, RATIOS)[0]
    dimension = np.linspace(0, 110, 300)
    fig, ax = plt.subplots()
    ax.plot(dimension, power_law(dimension, coefficient, exponent), color="#7A66B9",
            label=fr"$N/d = {coefficient:.2f} \cdot d^{{{exponent:.2f}}}$")
    ax.scatter(DIMENSIONS, RATIOS, facecolors="white", edgecolors="#7A66B9", zorder=3)
    for d, ratio in zip(DIMENSIONS, RATIOS):
        ax.annotate(f"({d:g}, {ratio:g})", (d, ratio), xytext=(5, -2), textcoords="offset points")
    ax.set(xlabel="Dimensionality", ylabel="Ratio of sample size to dimensionality", xlim=(0, 110), ylim=(0, 4.5))
    ax.legend(loc="lower right", frameon=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, bbox_inches="tight")
    print(f"N/d = {coefficient:.8f} * d^{exponent:.8f}")


if __name__ == "__main__":
    main()
