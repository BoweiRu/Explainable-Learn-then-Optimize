"""Joint total effects of the important-variable subset of each Fig4 module.

Run with the existing compatible scientific Python environment. No fitting or
simulation is performed. Source models, masks and numerical files are read-only.
The scenario-specific original normalization and generalized projection are kept.
"""
from pathlib import Path
import argparse
import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import time
import warnings

import joblib
import numpy as np
from scipy.stats.qmc import Sobol
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def indices_text(values):
    return ' '.join(map(str, values))


def run(cfg, published, output):
    started = time.time()
    name, d, n = cfg['name'], cfg['d'], cfg['n']
    source = ROOT / name / 'Learning'
    folder = output / name
    folder.mkdir(parents=True, exist_ok=True)
    assert sha(source / 'MSG.pkl') == cfg['model_sha256'], name + ': model changed'
    for f, expected in cfg['source_hashes'].items():
        original = (source / f).read_bytes()
        candidates = [original]
        if f.endswith('.py'):
            lf = original.replace(b'\r\n', b'\n')
            candidates.extend((lf, lf.replace(b'\n', b'\r\n')))
        if all(hashlib.sha256(data).hexdigest() != expected for data in candidates):
            raise ValueError(f'{name}: source changed: {f}')
    selected = np.flatnonzero(np.load(source / 'whether_to_optimize-Natural-Breaks.npy')) + 1
    assert selected.tolist() == cfg['selected_1based']
    assert sorted(j for g in cfg['modules'] for j in g['all_indices_1based']) == list(range(1, d + 1))
    for group in cfg['modules']:
        assert sorted(set(selected).intersection(group['all_indices_1based'])) == group['important_indices_1based']

    spec = importlib.util.spec_from_file_location('scenario_msg_' + name, source / 'MSG.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Historical pickles use __main__.BaggingMeta; never import a training entry point.
    globals()['BaggingMeta'] = module.BaggingMeta
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter('always')
        model = joblib.load(source / 'MSG.pkl')
    assert model.base_models[0].n_features_in_ == d
    assert model.obj == len(cfg['outputs'])
    bounds = np.asarray(cfg['bounds'], dtype=float)
    assert bounds.shape == (d, 2)
    q = Sobol(d=2*d, seed=cfg['seed']).random(n)
    q = q * np.tile(bounds[:, 1] - bounds[:, 0], 2) + np.tile(bounds[:, 0], 2)
    A, B = q[:, :d], np.roll(q[:, d:], cfg['shift_rows'], axis=0)

    def predict(x):
        return np.vstack([model.predict(x[i:i+2048])[0] for i in range(0, len(x), 2048)])

    raw, cache = {}, {}
    with threadpool_limits(limits=1):
        ya = predict(A)
        raw['baseline'] = ya
        assert np.all(np.isfinite(ya)) and np.all(ya.std(axis=0) > 0)
        za = ya / ya.std(axis=0)
        corr = np.corrcoef(za, rowvar=False)
        variance = np.mean(za**2, axis=0) - np.mean(za, axis=0)**2
        denominator = variance @ corr @ variance
        assert denominator > 1e-12

        def estimate(indices, key):
            cache_key = tuple(sorted(indices))
            if cache_key not in cache:
                hybrid = A.copy()
                cols = np.asarray(cache_key, dtype=int) - 1
                hybrid[:, cols] = B[:, cols]
                yh = predict(hybrid)
                assert np.all(np.isfinite(yh)) and np.all(yh.std(axis=0) > 0)
                raw[key] = yh
                zh = yh / yh.std(axis=0)
                total_variance = np.mean((za - zh)**2, axis=0) / 2
                values = np.r_[total_variance / variance,
                               (total_variance @ corr @ variance) / denominator]
                assert np.isfinite(values).all()
                cache[cache_key] = (values, key)
            values, raw_key = cache[cache_key]
            return values, raw_key

        groups = []
        assert len(cfg['modules']) == len(published['modules'])
        for i, (group, reference) in enumerate(zip(cfg['modules'], published['modules'])):
            row = dict(group)
            assert group['all_indices_1based'] == reference['indices_1based']
            full_effects, _ = estimate(group['all_indices_1based'], 'full_module_' + str(i))
            np.testing.assert_allclose(full_effects, reference['effects'], rtol=1e-8, atol=1e-10)
            row['full_module_effects'] = full_effects.tolist()
            important = group['important_indices_1based']
            if important:
                values, raw_key = estimate(important, 'important_module_' + str(i))
                np.testing.assert_allclose(values, reference['important_effects'], rtol=1e-8, atol=1e-10)
                row.update(status='computed', effects=values.tolist(), raw_prediction_key=raw_key)
                print(name, group['name'], important, values, flush=True)
            else:
                row.update(status='not_applicable_no_important_variables', effects=None,
                           raw_prediction_key=None)
            groups.append(row)

        # Reproduce saved singleton/generalized cumulative results, and a prior
        # full-module vector to validate every per-output column as well.
        pt = np.load(source / 'PT.npy')
        cumulative = np.load(source / 'cum_PT_descending.npy')
        order = np.argsort(-pt)
        assert set((order[:len(selected)] + 1).tolist()) == set(selected.tolist())
        controls = []
        for label, indices, expected in [
            ('top1', [int(order[0]) + 1], pt[order[0]]),
            ('top2_singleton', [int(order[1]) + 1], pt[order[1]]),
            ('all_important', selected.tolist(), cumulative[len(selected)-1]),
        ]:
            values, key = estimate(indices, 'control_' + label)
            controls.append(dict(name=label, indices_1based=indices,
                                 observed_overall=float(values[-1]), expected_overall=float(expected),
                                 max_abs_error=abs(float(values[-1])-float(expected)),
                                 raw_prediction_key=key))
        full = cfg['modules'][0]
        values, key = estimate(full['all_indices_1based'], 'control_full_module_0')
        controls.append(dict(name='previous_full_module_all_outputs',
                             indices_1based=full['all_indices_1based'],
                             observed_effects=values.tolist(),
                             expected_effects=full['full_module_effects_reference'],
                             max_abs_error=float(np.max(np.abs(values-np.asarray(full['full_module_effects_reference'])))),
                             raw_prediction_key=key))

    passed = all(c['max_abs_error'] < 1e-8 for c in controls)
    metadata = dict(scenario=name, outputs=cfg['outputs'] + ['Overall'], config=cfg,
                    status='computed_verified' if passed else 'control_mismatch', controls_pass=passed,
                    control_checks=controls, modules=groups,
                    normalization='Each baseline/hybrid output is divided by its own column population std, matching the original code.',
                    overall_formula='t @ C @ v / (v @ C @ v); t = mean((Z_A-Z_hybrid)^2, axis=0)/2',
                    per_output_formula='t / v; v = mean(Z_A^2, axis=0) - mean(Z_A, axis=0)^2',
                    baseline_variance=variance.tolist(), correlation_matrix=corr.tolist(),
                    load_warnings=[str(w.message) for w in captured],
                    versions={k: importlib.metadata.version(k) for k in
                              ['numpy', 'scipy', 'scikit-learn', 'xgboost', 'joblib']},
                    elapsed_seconds=time.time()-started,
                    scope='Existing MSG only; fresh predictions; no training, simulator calls, or changes to source models and Fig4.')
    np.savez_compressed(folder / 'raw_predictions.npz', **raw)
    (folder / 'calculation_metadata.json').write_text(json.dumps(metadata, indent=2)+'\n')
    assert passed, name + ': reproduction controls failed'
    with (folder / 'important_variable_module_total_effects.csv').open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(['module', 'n_important', 'n_module_inputs', 'important_indices_1based',
                         'status', *cfg['outputs'], 'Overall'])
        for row in groups:
            writer.writerow([row['name'], len(row['important_indices_1based']), len(row['all_indices_1based']),
                             indices_text(row['important_indices_1based']), row['status'],
                             *(row['effects'] if row['effects'] is not None else ['']*(len(cfg['outputs'])+1))])
    print(name, 'PASS', 'seconds', round(metadata['elapsed_seconds'], 2), flush=True)
    return metadata



if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scenario', choices=['Malaria', 'Junction', 'Reactor', 'Aircraft', 'Corridor', 'WFG3'])
    parser.add_argument('--output-dir', type=Path, default=HERE / 'output/Fig4_module_effects')
    args = parser.parse_args()
    data = HERE / 'data/Fig4'
    config = json.loads((data / 'module_effects_config.json').read_text())['systems']
    published = {row['name']: row for row in json.loads((data / 'Fig4_data.json').read_text())['systems']}
    for cfg in config:
        if args.scenario is None or args.scenario == cfg['name']:
            run(cfg, published[cfg['name']], args.output_dir)
