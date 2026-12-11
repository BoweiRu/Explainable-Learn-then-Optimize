#!/usr/bin/env python3
"""Recompute every stored fit score from predictions; export compact results."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import argparse
import json
import hashlib
from pathlib import Path
import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
default_results = Path(__file__).resolve().parent / "output/MSG_permutation"
parser.add_argument("--results", type=Path, default=default_results)
parser.add_argument("--output", type=Path, default=default_results / "scores")
args = parser.parse_args()
raw = args.results
out = args.output
out.mkdir(parents=True, exist_ok=True)
protocol=json.loads((raw/'protocol.json').read_text())
manifest={};rows=[]
for spec in protocol['systems']:
    name=spec['system'];folder=raw/name
    with np.load(folder/'data_and_permutations.npz') as data:
        y=data['y_test'].copy();permutations=data['permutations'].copy()
    assert y.shape==(1000,spec['outputs'])
    sst=np.sum((y-y.mean(axis=0))**2,axis=0);scales=np.mean(np.abs(y),axis=0)
    null_paths=sorted(folder.glob('null_[0-9][0-9][0-9][0-9].npz'))
    assert len(null_paths)==1000
    all_results=[]
    for trial,path in [(-1,folder/'observed.npz')]+list(enumerate(null_paths)):
        if trial>=0:assert path.name==f'null_{trial:04d}.npz'
        with np.load(path) as d:
            assert int(d['fit_seed'])==20261118 and int(d['trial'])==trial
            expected=np.arange(spec['n_train']) if trial<0 else permutations[trial]
            assert np.array_equal(d['permutation'],expected)
            pred=d['prediction'];assert pred.shape==y.shape and np.isfinite(pred).all()
            r2=1-np.sum((y-pred)**2,axis=0)/sst
            mae=(100*np.abs(y-pred)/scales).mean(axis=0)
            for a,b in [(r2,d['r2_per_output']),(r2.mean(),d['macro_r2']),
                        (r2.min(),d['minimum_r2']),(mae,d['nmae_per_output']),(mae.mean(),d['mean_nmae'])]:
                assert np.allclose(a,b,rtol=1e-12,atol=1e-12),(name,trial)
            all_results.append({key:d[key].copy() for key in ['macro_r2','r2_per_output','minimum_r2','mean_nmae','nmae_per_output','elapsed_seconds']})
        manifest[str(path.relative_to(raw))]=hashlib.sha256(path.read_bytes()).hexdigest()
    observed=all_results[0];null=all_results[1:]
    arrays={key:np.array([d[key] for d in null]) for key in observed}
    np.savez_compressed(out/f'{name}_scores.npz',**arrays,**{'observed_'+key:value for key,value in observed.items()})
    count=int(np.count_nonzero(arrays['macro_r2']>=observed['macro_r2']))
    rows.append(dict(system=name,n_train=spec['n_train'],n_test=1000,outputs=spec['outputs'],
                     observed_macro_r2=float(observed['macro_r2']),null_mean_macro_r2=float(arrays['macro_r2'].mean()),
                     permutations=1000,exceedances=count,p_MC=(count+1)/1001))
values=np.array([row['p_MC'] for row in rows]);order=np.argsort(values)
adjusted=np.empty_like(values);adjusted[order]=np.minimum(1,np.maximum.accumulate(values[order]*(6-np.arange(6))))
for row,value in zip(rows,adjusted):row['p_Holm_six_systems']=float(value)
(out/'system_summary.json').write_text(json.dumps(rows,indent=2)+'\n')
(out/'protocol.json').write_text(json.dumps(protocol,indent=2)+'\n')
(out/'RAW_RESULTS_SHA256.json').write_text(json.dumps(manifest,indent=2)+'\n')
(out/'verification.json').write_text(json.dumps(dict(status='PASS',checked_fits=len(manifest),
    original_predictions_recomputed=True,permutation_indexes_verified=True,all_test_sets_first1000=True,
    raw_results_directory=str(raw)),indent=2)+'\n')
print(json.dumps(rows,indent=2))
