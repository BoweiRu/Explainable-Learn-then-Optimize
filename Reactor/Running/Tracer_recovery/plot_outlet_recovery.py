"""Plot cumulative outlet recovery as a fraction of each run's injected tracer mass."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator, PercentFormatter
import numpy as np


DESIGNS = (
    ("screening", "Screened", "#52606b", "-"),
    ("xlo", "Optimized", "#74449c", (0, (4, 2))),
)


def read_design(root, name):
    folder = root / name
    budget = json.loads((folder / "tracer_mass_balance.json").read_text())["right_endpoint_kg"]
    tail = json.loads((folder / "tail_summary.json").read_text())
    if tail["status"] != "tail_resolved":
        raise ValueError(f"Outlet tail criterion was not met for {name}.")
    data = np.genfromtxt(folder / "tracer_balance_timeseries.csv", delimiter=",", names=True)
    t = data["time_s"]
    mass = data["cumulative_outlet_out_kg"]
    assert np.all(np.diff(t) > 0) and np.isfinite(mass).all()
    np.testing.assert_allclose([data["cumulative_inlet_in_kg"][-1], mass[-1]],
                               [budget["inlet_in"], budget["outlet_out"]])
    return np.r_[0., t], np.r_[0., mass], budget


def plot_outlet_recovery(root, output):
    data = {key: read_design(root, key) for key, *_ in DESIGNS}
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "Arial", "font.size": 8.5, "axes.linewidth": .8,
                         "pdf.fonttype": 42, "svg.fonttype": "none"})
    fig, ax = plt.subplots(figsize=(3.9, 2.65))
    summary = []
    with (output / "Reactor_outlet_recovery.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["design", "time_s", "injected_kg",
                         "cumulative_outlet_kg", "fraction_recovered"])
        for key, label, color, style in DESIGNS:
            t, mass, budget = data[key]
            injected = budget["inlet_in"]
            if not np.isfinite(injected) or injected <= 0:
                raise ValueError(f"Invalid injected tracer mass for {key}: {injected}")
            fraction = mass / injected
            ax.plot(t, fraction, color=color, linestyle=style, lw=1.55, label=label)
            ax.scatter(t[-1], fraction[-1], color=color, s=10, zorder=3)
            ax.annotate(f"{fraction[-1]:.1%}", xy=(t[-1], fraction[-1]), xytext=(-4, 7),
                        textcoords="offset points", ha="right", va="bottom", color=color,
                        fontsize=8.5)
            writer.writerows((key, ti, injected, mi, fi) for ti, mi, fi in zip(t, mass, fraction))
            summary.append({
                "design": key,
                "injected_mg": injected * 1e6,
                "outlet_mg": mass[-1] * 1e6,
                "outlet_recovery_percent": fraction[-1] * 100,
                "outlet_recovery_at_40_s_percent": np.interp(40.0, t, fraction) * 100,
                "inlet_return_mg": budget["inlet_out"] * 1e6,
                "inlet_return_percent": budget["inlet_out"] / budget["inlet_in"] * 100,
            })
    ax.set(xlim=(0, 155), ylim=(0, .60), xlabel="Simulation time (s)",
           ylabel="Injected tracer recovered\nat the outlet (%)")
    ax.xaxis.set_major_locator(MultipleLocator(30))
    ax.yaxis.set_major_locator(MultipleLocator(.2))
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0, symbol=""))
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(length=3, width=.8)
    ax.legend(loc="upper left", frameon=False, fontsize=8.5, handlelength=2.1)
    fig.subplots_adjust(left=.185, right=.98, bottom=.175, top=.96)
    for ext in ("svg", "pdf", "png"):
        fig.savefig(output / f"Reactor_outlet_recovery.{ext}", dpi=320, facecolor="white")
    plt.close(fig)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    here = Path(__file__).resolve().parent
    p.add_argument("run", nargs="?", type=Path, default=here / "data")
    p.add_argument("--output-dir", type=Path, default=here / "output")
    args = p.parse_args()
    plot_outlet_recovery(args.run, args.output_dir)
