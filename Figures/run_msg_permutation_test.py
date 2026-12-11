#!/usr/bin/env python3
"""Retrain source MSGs after joint training-input row permutations.

Independent, fixed first-1000 test rows are never permuted. All model settings
come directly from each system's MSG.py. Fixed algorithm randomness isolates
the input/target pairing permutation. No simulator calls or model selection.
"""
import os
for _key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_key] = "1"

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import time
import traceback
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import pandas as pd
import scipy
import sklearn
import xgboost
from sklearn.metrics import r2_score
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent / "output/MSG_permutation"
SYSTEMS = dict(Malaria=40, Junction=60, Reactor=150, Aircraft=180, Corridor=180, WFG3=400)
FIT_SEED = 20261118
PERMUTATION_SEED = 20261119
B = 1000


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, obj):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(obj, indent=2) + "\n")
    temp.replace(path)


def prepare():
    OUT.mkdir(parents=True, exist_ok=True)
    records = []
    for index, (name, n) in enumerate(SYSTEMS.items()):
        directory = ROOT / name / "MSG"
        sources = {key: directory / value for key, value in dict(
            X_train="Training_set.xlsx", y_train="y_Training_set.xlsx",
            X_test="Testing_set.xlsx", y_test="y_Testing_set.xlsx",
            model="MSG.py").items()}
        arrays = {key: pd.read_excel(path, header=None).values.astype(float)
                  for key, path in sources.items() if key != "model"}
        arrays = {key: value[:n if "train" in key else 1000].copy() for key, value in arrays.items()}
        assert arrays["X_train"].shape[0] == n
        assert arrays["X_test"].shape[0] == 1000
        assert all(np.isfinite(value).all() for value in arrays.values())
        assert np.all(np.var(arrays["y_test"], axis=0) > 0)
        train_rows = {tuple(row) for row in arrays["X_train"]}
        assert not any(tuple(row) in train_rows for row in arrays["X_test"]), "Exact train/test input overlap"
        folder = OUT / name
        folder.mkdir(exist_ok=True)
        permutations = np.vstack([np.random.default_rng(np.random.SeedSequence(
            [PERMUTATION_SEED, index, b])).permutation(n) for b in range(B)])
        assert all(np.array_equal(np.sort(row), np.arange(n)) for row in permutations)
        np.savez_compressed(folder / "data_and_permutations.npz", **arrays, permutations=permutations)
        record = dict(system=name, n_train=n, n_test=1000, input_dimension=arrays["X_train"].shape[1],
                      outputs=arrays["y_train"].shape[1],
                      source_sha256={str(path.relative_to(ROOT)): digest(path) for path in sources.values()},
                      prepared_data_sha256=digest(folder / "data_and_permutations.npz"))
        records.append(record)
        print(f"Prepared {name}: N={n}, d={record['input_dimension']}, m={record['outputs']}", flush=True)
    write_json(OUT / "protocol.json", dict(
        systems=records, permutations_per_system=B, fit_seed=FIT_SEED, permutation_seed=PERMUTATION_SEED,
        primary_statistic="Equal-weight mean of per-output test R2; each output uses its own fixed test SST.",
        primary_formula="T = mean_j[1 - sum_i((y_ij - yhat_ij)^2) / sum_i((y_ij - mean_test(y_j))^2)]",
        secondary_statistics="Per-output R2, minimum per-output R2, and equal-weight mean normalized MAE in percent (same definition as the ECDF figures).",
        permutation="One permutation of all training X rows jointly across columns; Y is fixed. This preserves within-X and within-Y dependence and breaks X-Y row pairing.",
        test_design="Fixed independent first 1000 existing test rows. Test inputs and targets unchanged. Not OOF/CV.",
        algorithm="Import each original MSG.py BaggingMeta; ten bootstrap XGBoost models, one GP per output with ten optimizer restarts. Same global fit seed for observed and all permuted fits. All preprocessing refit within each training fit.",
        observed="One fresh, unpermuted fit under exactly the same algorithm seed and settings as each null fit. Historical ten-fit predictions are not the observed test statistic.",
        null="Training input-target pairings are exchangeable under no predictive association. Inference conditional on these training/test samples and algorithm seed; not a causal test.",
        p_value="Upper-tail Monte Carlo p=(1+count(T_perm>=T_obs))/(B+1). Minimum attainable at B=1000 is 1/1001.",
        multiplicity="Report raw Monte Carlo p and Holm-adjusted p across six system-level primary tests. Per-output values are exploratory.",
        hyperparameter_selection="No hyperparameter tuning or selection on test outcomes; original source defaults fixed.",
        versions=dict(python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__,
                      sklearn=sklearn.__version__, xgboost=xgboost.__version__),
        new_simulator_evaluations=0))


def metrics(y, prediction):
    per_output = np.asarray(r2_score(y, prediction, multioutput="raw_values"))
    nmae = (100 * np.abs(y - prediction) / np.mean(np.abs(y), axis=0)).mean(axis=0)
    return dict(r2_per_output=per_output, macro_r2=np.array(per_output.mean()),
                minimum_r2=np.array(per_output.min()), nmae_per_output=nmae,
                mean_nmae=np.array(nmae.mean()))


def one_fit(name, trial):
    folder = OUT / name
    destination = folder / ("observed.npz" if trial < 0 else f"null_{trial:04d}.npz")
    if destination.exists():
        with np.load(destination) as result:
            return float(result["elapsed_seconds"]), float(result["macro_r2"])
    with np.load(folder / "data_and_permutations.npz") as data:
        X, y, X_test, y_test = (data[key].copy() for key in ("X_train", "y_train", "X_test", "y_test"))
        permutation = np.arange(len(X)) if trial < 0 else data["permutations"][trial].copy()
    source = ROOT / name / "MSG" / "MSG.py"
    spec = importlib.util.spec_from_file_location(f"source_msg_{name}", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    np.random.seed(FIT_SEED)
    start = time.perf_counter()
    with threadpool_limits(limits=1), warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        model = module.BaggingMeta(obj=y.shape[1])
        model.fit(X[permutation], y)
        prediction, _ = model.predict(X_test)
    elapsed = time.perf_counter() - start
    assert prediction.shape == y_test.shape and np.isfinite(prediction).all()
    values = metrics(y_test, prediction)
    temporary = destination.with_suffix(".tmp.npz")
    np.savez_compressed(temporary, prediction=prediction, permutation=permutation,
                        elapsed_seconds=elapsed, fit_seed=FIT_SEED, trial=trial, **values)
    temporary.replace(destination)
    if caught:
        warning_counts = {}
        for warning in caught:
            key = f"{warning.category.__name__}: {warning.message}"
            warning_counts[key] = warning_counts.get(key, 0) + 1
        write_json(destination.with_suffix(".warnings.json"), warning_counts)
    return elapsed, float(values["macro_r2"])


def run(name, count, observed=True):
    if observed:
        seconds, score = one_fit(name, -1)
        print(f"{name} observed R2={score:.6f}, fit={seconds:.2f}s", flush=True)
    for b in range(count):
        seconds, score = one_fit(name, b)
        if b < 3 or (b + 1) % 10 == 0:
            print(f"{name} null {b+1}/{count}, R2={score:.6f}, fit={seconds:.2f}s", flush=True)
    return count


def status():
    for name in SYSTEMS:
        files = list((OUT / name).glob("null_[0-9][0-9][0-9][0-9].npz"))
        times=[]
        for path in files:
            with np.load(path) as data: times.append(float(data["elapsed_seconds"]))
        print(name, len(files), "/", B, "median_fit_seconds", round(float(np.median(times)), 2) if times else None, flush=True)


def run_all(workers):
    # Observed scores are refit once with the very same seed as every null fit.
    for name in SYSTEMS:
        seconds, score = one_fit(name, -1)
        print(f"{name} observed R2={score:.6f}, fit={seconds:.2f}s", flush=True)
    jobs = [(name, b) for b in range(B) for name in SYSTEMS
            if not (OUT / name / f"null_{b:04d}.npz").exists()]
    print(f"Launching {len(jobs)} remaining null fits with {workers} workers", flush=True)
    write_json(OUT / "run_state.json", dict(status="running", workers=workers,
               pid=os.getpid(), requested_per_system=B, started_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())))
    completed = 0
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(one_fit, name, b): (name, b) for name, b in jobs}
        for future in as_completed(futures):
            name,b=futures[future]
            try:
                seconds,score=future.result()
            except Exception:
                write_json(OUT / "run_failure.json", dict(system=name,trial=b,traceback=traceback.format_exc()))
                raise
            completed += 1
            if completed % 10 == 0 or completed == len(jobs):
                counts={s:len(list((OUT/s).glob("null_[0-9][0-9][0-9][0-9].npz"))) for s in SYSTEMS}
                write_json(OUT / "progress.json",dict(completed=counts,last_system=name,last_trial=b,
                           last_fit_seconds=seconds,updated_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())))
                print(f"Completed {completed}/{len(jobs)} new fits; totals {counts}",flush=True)
    write_json(OUT / "run_state.json",dict(status="completed",workers=workers,
               completed_per_system=B,finished_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "pilot", "run", "all", "status"])
    parser.add_argument("--system", choices=list(SYSTEMS))
    parser.add_argument("--count", type=int, default=B)
    parser.add_argument("--workers", type=int, default=6)
    args=parser.parse_args()
    if args.action == "prepare": prepare()
    elif args.action == "status": status()
    elif args.action == "all": run_all(args.workers)
    elif args.action == "pilot":
        for name in ([args.system] if args.system else SYSTEMS): run(name, 2)
    else:
        if not args.system: parser.error("run requires --system")
        assert 0 < args.count <= B
        run(args.system, args.count)
