# Reproducing the manuscript figures

Use Python 3.9 or newer. The SVGs linked below are the vector assets embedded in the 2026-12-10 manuscript
and Supplementary Information. The plotting commands rebuild the quantitative
panels from the archived tables and arrays. The commands run from the repository
root and write to the relevant `output/` directory.

```bash
python -m pip install -r Figures/requirements.txt
```

Use locally installed Arial and Cambria Math for the manuscript typography.
`plot_fig4.py` and `plot_supplementary_fig10.py` accept `--cambria-math-font`,
and `plot_fig6.py` accepts `--cambria-font`. For Figs. 3, S8 and S9, set
`XLO_CAMBRIA_MATH` to the local Cambria Math TTF or Cambria TTC if it is outside
the default system or Office search paths.

## Main figures

| Figure | Command or source |
| --- | --- |
| [Fig. 1](../Fig1.svg), [Fig. 2](../Fig2.svg) | Workflow and experimental setup illustrations. |
| [Fig. 3](Fig3.svg) | `python Figures/plot_fig3.py` reads the six `MSG/` folders for WMAPE curves and [MSG_permutation](data/MSG_permutation/) for the permutation distributions. |
| [Fig. 4](Fig4.svg) | `python Figures/plot_fig4.py` reads [Fig4_data.json](data/Fig4/Fig4_data.json). It verifies the natural-breaks representative masks and exports the individual, cumulative and module-level values. |
| [Fig. 5](Fig5.svg) | `python Figures/plot_fig5.py` reads the six `Optimization/` folders for RHR and Pareto fronts. WFG 3 MOBO (100) uses eight available runs. Lower RHR indicates larger dominated hypervolume. The open diamonds mark the lower limits of the displayed axes. |
| [Fig. 6](../Cross_domain_insights/Fig6.svg) | `python Cross_domain_insights/plot_fig6.py` draws cNDI and W90 from the [cross-domain inputs](../Cross_domain_insights/README.md). |

The Fig. 3 learning curves use pooled WMAPE across outputs and all archived test
rows for each fit. The permutation test uses the first 1,000 held-out
configurations per system. Jointly permuting the training inputs keeps all
columns of a row together and holds the targets fixed. Each plotted permutation
score averages test R² across outputs. The exact one-sided Monte Carlo p-value
in each case is `1/1001`.

The saved permutation statistics are sufficient to redraw the published
figure. To rerun the fits, install XGBoost and threadpoolctl and use a compatible
scientific Python environment. Software versions and input hashes are in the
[run protocol](data/MSG_permutation/protocol.json).

```bash
python Figures/run_msg_permutation_test.py prepare
python Figures/run_msg_permutation_test.py all --workers 6
python Figures/collect_msg_permutation_scores.py
python Figures/plot_fig3.py --scores-dir Figures/output/MSG_permutation/scores
```

To recompute Fig. 4's whole-module and representative-subset effects from saved
surrogates, install the model dependencies used with the archived pickles, then
run `python Figures/compute_module_effects.py`. Add `--scenario Aircraft` to run
a single case. The calculation substitutes each group of coordinates together
and checks its output against the archived figure data.

```bash
python -m pip install numpy==1.26.4 scipy==1.13.1 scikit-learn==1.2.2 joblib==1.4.2 xgboost==2.0.3 threadpoolctl
```

## Extended Data

| Figure | Command or source |
| --- | --- |
| [Extended Data Fig. 1](../XLO/Extended%20Data%20Fig1.svg) | Workflow schematic in [XLO](../XLO/README.md). |
| [Extended Data Fig. 2](Extended%20Data%20Fig2.svg) | `python Figures/fit_sample_size_ratio.py` reproduces the MSG power-law fit to grouped `(d, N/d)` anchors (30, 2), (60, 3), and (100, 4). The supplied manuscript SVG includes the illustrative exponential curve. |
| [Extended Data Fig. 3](Extended%20Data%20Fig3.svg) | `python Figures/extended_data_objectives.py` selects the two configurations per system using the objective scores below. `python Reactor/Running/Tracer_recovery/plot_outlet_recovery.py` redraws the recovery curve in c. `python Figures/plot_wfg3_error_maps.py` redraws the UMAP error maps in f. |

The two configurations in each system minimize the sum of objectives divided by
their initial-sample standard deviations (sample SD), separately among the
initial observations and among the final XLO fronts pooled across runs. The
[archived objective values](data/Extended_Data_Fig3/objective_values.json)
include the original zero-based row and repetition indices.

For the reactor, each curve is divided by the corresponding simulation's
injected tracer mass. The [two-run CFD setup and plot](../Reactor/Running/Tracer_recovery/README.md)
include the time series and endpoint mass balances. The WFG 3 panel uses the
shared UMAP coordinates for 1,000 test rows and the MSG refitted on archived
run 8 (zero-based). The [WFG 3 panel data](../WFG3/MSG/UMAP/) contain the
coordinates, true objectives, predictions and normalized errors. To regenerate
the predictions with XGBoost, run `python WFG3/MSG/UMAP/refit_map.py`, then pass
`--source WFG3/MSG/UMAP/output/repetition-8.csv` to the plotter.

## Supplementary figures

| Figure | Command or source |
| --- | --- |
| Figures 1–5 | MSG, learning and optimization stages under [XLO](../XLO/README.md). |
| Figures 6–7 | Network setup and scenario inputs under [Junction](../Junction/Running/README.md) and [Corridor](../Corridor/Running/README.md). |
| [Figure 8](Supplementary%20Figure%208.svg) | `python Figures/plot_supplementary_fig8.py` computes the mean of ten ECDFs over the first 1,000 test rows. The manuscript uses the central-99% view. The script also writes a full-range view. |
| [Figure 9](Supplementary%20Figure%209.svg) | `python Figures/plot_supplementary_fig9.py` rebuilds the MSG variant comparison with the original WMAPE calculation. |
| [Figure 10](Supplementary%20Figure%2010.svg) | `python Figures/plot_supplementary_fig10.py` reads the `Learning/PT-convergence.npy` arrays. It shows the summed total effects for five systems and WMAPE relative to the reference effects for WFG 3. |
| Figures 11–16 | Run-specific radar scripts and PS arrays in each system's `Optimization/<algorithm>/Results/`, in the order Malaria, Junction, Reactor, Aircraft, Corridor, WFG 3. |
| [Figure 17](Supplementary%20Figure%2017.svg) | Published time comparison. See `Running/Time-Training-set.npy`, learning-stage time files and per-run optimization time traces. |
| [Figure 18](Supplementary%20Figure%2018.svg) | `Material/Learning/Sensitivity Index Bar Chart.py` and the accompanying material sensitivity arrays. |

The figure alignment auditor in this folder is distributed under its
[Apache 2.0 license](LICENSE-nature-skills.txt).
