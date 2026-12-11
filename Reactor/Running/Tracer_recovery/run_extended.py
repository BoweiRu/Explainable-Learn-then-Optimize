"""Run the original CFD route with extended time and tracer mass accounting."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import traceback

import numpy as np

from tracer_balance import check_balance

HERE = Path(__file__).resolve().parent
OUTPUT = Path("/rtd-results")
LIBRARY = "/tmp/xlo-rtd-lib/libXloRtdFlux.so"
LOGGER = """
    outwardTracerRTD
    {
        type xloRtdFlux;
        libs ("/tmp/xlo-rtd-lib/libXloRtdFlux.so");
        executeControl timeStep;
        executeInterval 1;
        writeControl none;
    }
"""


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def extend_controls(path, end_time):
    original = path.read_text()
    new, count = re.subn(r"(?m)^([ \t]*endTime[ \t]+)30(?:\.0+)?[ \t]*;",
                         lambda match: match[1] + f"{end_time};", original)
    if count != 1:
        raise ValueError("Expected exactly one original endTime 30 entry.")
    # Append after the scalar transport objects so this samples the advanced s field.
    start = re.search(r"(?m)^functions\s*\{", new)
    if start is None:
        raise ValueError("Could not find the functions dictionary.")
    depth = 1
    tail = re.compile(r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\])*\"|[{}]", re.S)
    for token in tail.finditer(new, start.end()):
        if token[0] == "{":
            depth += 1
        elif token[0] == "}":
            depth -= 1
            if depth == 0:
                path.write_text(new[:token.start()] + LOGGER + new[token.start():])
                return
    raise ValueError("Unclosed functions dictionary.")


def summarize(out, end_time, baseline_times, baseline_values):
    data = np.loadtxt(str(out / "outlet_flux_raw.csv"), delimiter=",", skiprows=1)
    t, c, q_out, q_back, tracer, mass = data.T
    if len(t) < 2 or not np.isfinite(data).all() or not np.all(np.diff(t) > 0):
        raise ValueError("Outlet record is incomplete or has invalid times.")
    np.testing.assert_allclose(mass, 990.0 * tracer, rtol=1e-12, atol=0)
    # The original log prints time with limited precision. A matched record
    # checks that the new recorder runs after scalar transport at the same step.
    baseline = np.column_stack((baseline_times, baseline_values))
    np.savetxt(str(out / "outlet_benchmark_log.csv"), baseline, delimiter=",",
               header="time_s,outlet_area_mean_s", comments="", fmt="%.17g")
    np.testing.assert_allclose(t, baseline[:, 0], rtol=6e-6, atol=1e-10)
    np.testing.assert_allclose(c, baseline[:, 1], rtol=8e-5, atol=1e-12)

    balance = check_balance(out, t, mass)

    c_peak, tracer_peak = float(np.max(c)), float(np.max(tracer))
    if c_peak <= 1e-8 or tracer_peak <= 1e-12:
        raise ValueError("No detectable tracer pulse reached the outlet.")
    last_active = float(t[np.flatnonzero(
        (np.abs(c) > 0.001 * c_peak) | (np.abs(tracer) > 0.001 * tracer_peak))[-1]])
    tail_passed = (t[-1] >= 60 and t[-1] - last_active >= 10)
    # Integrate on the real adaptive time grid. Preserve the original signed
    # scalar products in outlet_flux_raw.csv for independent checks.
    positive_mass = np.maximum(mass, 0.0)
    increments = (positive_mass[1:] + positive_mass[:-1]) * np.diff(t) / 2
    cumulative = np.r_[0.0, np.cumsum(increments)]
    emitted = cumulative[-1]
    tau = np.trapz(t * positive_mass, t) / emitted
    np.savetxt(str(out / "outlet_flux_rtd.csv"),
               np.column_stack((t, t / tau, positive_mass / emitted,
                                tau * positive_mass / emitted, cumulative / emitted)),
               delimiter=",", header="time_s,theta,E_flux_s_inv,E_flux_dimensionless,cumulative_fraction",
               comments="", fmt="%.17g")
    np.savetxt(str(out / "outlet_flux_cumulative.csv"),
               np.column_stack((t, cumulative)), delimiter=",",
               header="time_s,cumulative_equivalent_tracer_kg", comments="", fmt="%.17g")
    report = {
        "status": "tail_resolved" if tail_passed else "tail_unresolved",
        "end_time_cap_s": end_time,
        "last_sample_s": float(t[-1]),
        "sample_count": len(t),
        "last_above_threshold_s": last_active,
        "continuous_low_tail_s": float(t[-1] - last_active),
        "tail_rule": "t >= 60 s and both absolute concentration and outward tracer rate below or equal to 0.1% of their own peak for at least 10 s",
        "outlet_area_mean_s_peak": c_peak,
        "equivalent_outward_tracer_kg_s_peak": float(np.max(mass)),
        "equivalent_outward_tracer_kg_s_last": float(mass[-1]),
        "equivalent_tracer_mass_kg_per_unit_inlet_mass_fraction": float(emitted),
        "rho_kg_m3_assumed": 990.0,
        "outward_flux": "Advective only. Sum of phi*s over outlet faces with phi>0 at each CFD time step. s is normalized. Equivalent kg/s uses rho=990 and a unit inlet mass fraction.",
        "flux_weighted_mean_time_s": float(tau),
        "flux_rtd_scope": "Normalized over the simulated observation window. Use as complete-tail evidence only if status is tail_resolved."
    }
    write_json(out / "tail_summary.json", report)
    print(json.dumps(report, indent=2), flush=True)
    print(json.dumps({"tracer_mass_balance": balance["right_endpoint_kg"]}, indent=2), flush=True)
    return tail_passed


def run_case(which, end_time, out):
    spec = json.loads((HERE / f"{which}.json").read_text())
    write_json(out / "design.json", spec)
    os.chdir("/root")
    sys.path[:0] = ["/root/reactor_design_problem", "/root"]
    import functions

    route = functions.app.view_functions["full_pulsed_flow"]
    scope = route.__globals__
    solver, fitter = scope["run_cfd"], scope["calculate_N_clean"]
    for source, target in [(functions.__file__, "functions_from_image.py"),
                           (fitter.__code__.co_filename, "utils_from_image.py")]:
        shutil.copyfile(source, str(out / target))
    shutil.copyfile(LIBRARY, str(out / "libXloRtdFlux.so"))
    os.environ["RTD_FLUX_CSV"] = str(out / "outlet_flux_raw.csv")
    os.environ["RTD_BALANCE_CSV"] = str(out / "tracer_balance_raw.csv")
    result = {}

    def extended_solver(case_id, parallel):
        if not parallel:
            raise RuntimeError("The requested 10-rank configuration did not initialize.")
        case = Path(case_id).resolve()
        ctrl = case / "system/controlDict"
        original_path = out / "controlDict_original"
        shutil.copyfile(str(ctrl), str(original_path))
        extend_controls(ctrl, end_time)
        if not re.search(r"\binternalField\s+uniform\s+0(?:\.0*)?\s*;", (case / "0/s").read_text()):
            raise ValueError("Expected zero initial tracer inventory.")
        for rel in ("system/controlDict", "system/decomposeParDict", "system/fvSolution",
                    "system/fvSchemes", "0/U", "0/s", "constant/transportProperties"):
            src = case / rel
            dest = out / "case_settings" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(str(src), str(dest))
        write_json(out / "run_config.json", {
            "case": which, "case_path_in_container": str(case), "end_time_cap_s": end_time,
            "parallel": parallel, "cpus": spec["request"]["cpus"],
        })
        return solver(case_id, parallel)

    class SolverDataCaptured(Exception):
        """Return from the Flask route after the original solver finishes."""

    def record_solver_series(values, times, _):
        result.update(times=times, values=values)
        # The old fit is defined on area-mean concentration. This run collects
        # an outward-mass RTD and never reports that fit as a benchmark score.
        raise SolverDataCaptured

    scope["run_cfd"] = extended_solver
    scope["calculate_N_clean"] = record_solver_series
    functions.app.config["TESTING"] = True
    with functions.app.test_client() as client:
        try:
            response = client.post("/full_pulsed_flow", json=spec["request"])
        except SolverDataCaptured:
            return summarize(out, end_time, result["times"], result["values"])
        raise RuntimeError("CFD did not return an outlet series. HTTP " + str(response.status_code))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=["screening", "xlo"])
    parser.add_argument("end_time", type=int)
    args = parser.parse_args()
    if args.end_time < 60:
        parser.error("end_time must be at least 60 s.")
    results = OUTPUT / args.case
    results.mkdir(exist_ok=False)
    try:
        complete = run_case(args.case, args.end_time, results)
    except Exception:
        (results / "error.txt").write_text(traceback.format_exc())
        raise
    if not complete:
        print("CFD finished, but the tail criterion was not reached at the time cap.", flush=True)
