"""Redraw the WFG 3 repetition-8 error maps for the full lower-panel width."""

from pathlib import Path
import argparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.colors import PowerNorm
import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "WFG3/MSG/UMAP"
from audit_panel_alignment import require_matplotlib_panel_alignment

WIDTH, HEIGHT = 374.4, 236


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE / "output/WFG3_error_maps")
    parser.add_argument("--source", type=Path, default=DATA / "repetition-8.csv")
    args = parser.parse_args()
    assets = args.output_dir
    assets.mkdir(parents=True, exist_ok=True)
    data = np.genfromtxt(args.source, delimiter=",", names=True)
    xy = np.column_stack((data["UMAP1"], data["UMAP2"]))
    errors = np.column_stack([data[f"f{i}_NAE_percent"] for i in range(1, 6)])
    truth = np.column_stack([data[f"f{i}_true"] for i in range(1, 6)])
    prediction = np.column_stack([data[f"f{i}_MSG"] for i in range(1, 6)])
    np.testing.assert_allclose(errors, 100 * np.abs(prediction - truth) / np.mean(np.abs(truth), axis=0))
    np.testing.assert_array_equal(data["test_row_1based"], np.arange(1, 1001))
    assert errors.shape == (1000, 5) and np.isfinite(errors).all()
    vmax = np.ceil(errors.max() * 100) / 100
    if args.source.resolve() == (DATA / "repetition-8.csv").resolve():
        assert vmax == 131.49
    norm = PowerNorm(gamma=.5, vmin=0, vmax=vmax)
    palette = ListedColormap(np.load(DATA / "colormap.npy", allow_pickle=False) / 255)
    # Preserve the drawing order of the original repetition-8 figure.
    order = np.random.default_rng(314159).permutation(len(xy))
    mid = (xy.max(axis=0) + xy.min(axis=0)) / 2
    radius = .54 * np.ptp(xy, axis=0).max()

    plt.rcParams.update({"font.family": "Arial", "font.size": 12,
                         "svg.fonttype": "none", "pdf.fonttype": 42, "axes.linewidth": .85})
    fig = plt.figure(figsize=(WIDTH / 72, HEIGHT / 72))

    def axes(left, top, width, height):
        return fig.add_axes((left / WIDTH, 1 - (top + height) / HEIGHT,
                             width / WIDTH, height / HEIGHT))

    def label(x, y, value, size=12, **kwargs):
        fig.text(x / WIDTH, 1 - y / HEIGHT, value, fontsize=size, ha="center", va="center", **kwargs)

    # Keep the original 2 + 3 arrangement and give the lower row the full panel width.
    left, right, gutter = 24, 4, 12
    pane_width = (WIDTH - left - right - 2 * gutter) / 3
    pane_height = 81
    step = pane_width + gutter
    pane_axes = []
    for j, (x, top) in enumerate([(left + .5*step, 43), (left + 1.5*step, 43),
                                  (left, 140), (left + step, 140), (left + 2*step, 140)]):
        ax = axes(x, top, pane_width, pane_height)
        pane_axes.append(ax)
        ax.scatter(*xy[order].T, c=errors[order, j], cmap=palette, norm=norm,
                   s=3.25, edgecolors="none", linewidths=0)
        rx = radius * pane_width / pane_height
        ax.set(xlim=(mid[0] - rx, mid[0] + rx), ylim=(mid[1] - radius, mid[1] + radius),
               xticks=[], yticks=[])
        ax.spines[["right", "top"]].set_visible(False)
        label(x + pane_width / 2, top - 5.8, f"$f_{j+1}$", size=12)

    bar = axes(47, 14, WIDTH - 78, 6)
    bar.imshow(np.linspace(0, 1, 1024)[None, :], cmap=palette, vmin=0, vmax=1,
               aspect="auto", extent=(0, 1, 0, 1), interpolation="nearest")
    ticks = np.array([0, 1, 5, 20, 50, vmax])
    bar.set(xticks=norm(ticks), yticks=[], xticklabels=[f"{t:g}" for t in ticks])
    bar.tick_params(axis="x", labelsize=11.5, length=2, pad=.9)
    label(WIDTH / 2 + 8, 6.6, "Normalized absolute error (%)", 12)
    label(WIDTH / 2 + 10, 230, "UMAP 1")
    label(6.5, 132, "UMAP 2", rotation=90, rotation_mode="anchor")

    require_matplotlib_panel_alignment(
        fig, axes=pane_axes, panel_ids=[f"f{i}" for i in range(1, 6)],
        row_groups=[["f1", "f2"], ["f3", "f4", "f5"]],
        json_out=assets / "wfg3_wide_alignment.json",
    )
    fig.savefig(assets / "wfg3_repetition8_wide.svg", dpi=600, transparent=True)
    fig.savefig(assets / "wfg3_repetition8_wide.pdf", dpi=600, transparent=True)
    fig.savefig(assets / "wfg3_repetition8_wide.png", dpi=600, transparent=True)
    plt.close(fig)


if __name__ == "__main__":
    main()
