# Coiled-tube reactor tracer recovery

This folder supplies panel c of Extended Data Fig. 3. The two CFD simulations
use the designs in `screening.json` and `xlo.json`. Each curve divides the
cumulative mass leaving the outlet by the tracer mass injected in that
simulation. The archived runs injected about 77.61 mg (Screened) and 47.03 mg
(Optimized).

Run the plot from this directory with the archived mass balance records in
`data/`.

```bash
python plot_outlet_recovery.py
```

The SVG, PDF, PNG and numerical CSV are saved to `output/`. To use new
simulation results, pass the path of the run directory as the first argument.
The plotting script checks that the tracer mass totals match the time series
and that the recorded outlet tail criterion was met.

## CFD rerun

Load the original `benchmark:complete` image as described in the
[Reactor evaluator README](../README.md). From this directory in PowerShell,
run the preflight, then start both designs after a successful preflight.

```powershell
.\run_extended.ps1 -Case preflight
.\run_extended.ps1 -Case both -EndTime 180
```

The script checks the image ID against the archived run. Each design exports
fluxes, integrated mass balances and outlet tail diagnostics under `results/`.
