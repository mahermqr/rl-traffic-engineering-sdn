#!/usr/bin/env python3
"""
Fresh test set for the v3 study (EC499).

The original test set (workload seed 42, unseen mesh seeds 1-10) was looked at while the
earlier studies were revised, so it can no longer be treated as untouched.  Before any v3 model
was trained, a fresh test set was fixed (archive/v2_no_cost_feature/V3_PROTOCOL.md):

    workload seed 2031, unseen mesh seeds 11-20

This script scores every policy on it, once, with the models already selected on validation
data: the deployed model, every trained model of the multi-seed study, and all baselines.
Nothing here feeds back into training or model selection.

Writes logs/fresh_test_results.json (copied to EC499report/report_artifacts/data/).
Usage: python evaluate_fresh_test.py
"""

import json
import os
import shutil
import sys

_CURR_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(_CURR_DIR)
for _p in (BASE_DIR, os.path.join(BASE_DIR, 'agent'), os.path.join(BASE_DIR, 'controller'),
           os.path.join(BASE_DIR, 'topology'), _CURR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np

import config
from benchmark_routing_algorithms import run_routing_tournament
from evaluate_unseen_topologies import build_unseen_topologies

FRESH_WORKLOAD_SEED = 2031
FRESH_MESH_SEEDS = (11, 10)          # (first seed, count) -> mesh seeds 11..20
DQN = 'DQN (Ours)'


def _protocols():
    return {
        'standard': {},
        'heavy': {'flow_count': config.HEAVY_PROTOCOL_FLOWS, 'demand_range': config.HEAVY_PROTOCOL_DEMAND_MBPS},
    }


def _score(model_path=None, baselines=False):
    """Per-instance routing cost on the fresh fabrics and meshes, for both workloads."""
    algos = None if baselines else [DQN]
    meshes = build_unseen_topologies(FRESH_MESH_SEEDS[1], FRESH_MESH_SEEDS[0])
    out = {}
    for name, proto in _protocols().items():
        fab = run_routing_tournament(model_path=model_path, seed=FRESH_WORKLOAD_SEED, algorithms=algos,
                                     generate_plots=False, verbose=False, save_json=False, **proto)
        mesh = run_routing_tournament(model_path=model_path, seed=FRESH_WORKLOAD_SEED, algorithms=algos,
                                      generate_plots=False, verbose=False, save_json=False,
                                      custom_topologies=meshes, **proto)
        if baselines:
            fab['routing_cost'].pop(DQN, None)
            mesh['routing_cost'].pop(DQN, None)
        out[name] = {
            'fabric_topologies': fab['topologies'],
            'mesh_topologies': mesh['topologies'],
            'fabric_cost': {a: [float(x) for x in v] for a, v in fab['routing_cost'].items()},
            'mesh_cost': {a: [float(x) for x in v] for a, v in mesh['routing_cost'].items()},
        }
        if not baselines:
            for key in ('bottleneck_util', 'latency_ms', 'packet_loss_pct'):
                out[name][f'fabric_{key}'] = [float(x) for x in fab[key][DQN]]
    return out


def main():
    with open(os.path.join(config.LOGS_DIR, 'multiseed_summary.json')) as f:
        study = json.load(f)
    deployed = _score(config.DEFAULT_MODEL_PATH)
    base = _score(config.DEFAULT_MODEL_PATH, baselines=True)

    runs = []
    for r in study['runs']:
        s = _score(os.path.join(BASE_DIR, r['run_dir'], 'model.pth'))
        runs.append({'gamma': r['gamma'], 'seed': r['seed'],
                     'fabric_mean_cost': {p: float(np.mean(s[p]['fabric_cost'][DQN])) for p in s},
                     'mesh_mean_cost': {p: float(np.mean(s[p]['mesh_cost'][DQN])) for p in s}})

    summary = {}
    for p in _protocols():
        row = {'D3QN (deployed)': {'fabric_mean': float(np.mean(deployed[p]['fabric_cost'][DQN])),
                                   'mesh_mean': float(np.mean(deployed[p]['mesh_cost'][DQN]))}}
        for a in base[p]['fabric_cost']:
            row[a] = {'fabric_mean': float(np.mean(base[p]['fabric_cost'][a])),
                      'mesh_mean': float(np.mean(base[p]['mesh_cost'][a]))}
        summary[p] = row

    result = {
        'protocol': {
            'workload_seed': FRESH_WORKLOAD_SEED,
            'mesh_seeds': list(range(FRESH_MESH_SEEDS[0], FRESH_MESH_SEEDS[0] + FRESH_MESH_SEEDS[1])),
            'fixed_before_training': 'archive/v2_no_cost_feature/V3_PROTOCOL.md',
            'note': 'evaluated once, after model selection on validation data; never used for any choice',
        },
        'deployed': {'gamma': study['deployed']['gamma'], 'seed': study['deployed']['seed'], 'scores': deployed},
        'baselines': base,
        'runs': runs,
        'summary': summary,
    }
    out = os.path.join(config.LOGS_DIR, 'fresh_test_results.json')
    with open(out, 'w') as f:
        json.dump(result, f, indent=2)
    data_dir = os.path.join(BASE_DIR, 'EC499report', 'report_artifacts', 'data')
    shutil.copy2(out, os.path.join(data_dir, 'fresh_test_results.json'))
    print(f"[fresh test] written to {out}")
    for p, row in summary.items():
        print(f"  {p}:")
        for a, v in sorted(row.items(), key=lambda kv: kv[1]['fabric_mean']):
            print(f"    {a:<20} fabrics {v['fabric_mean']:8.3f} | meshes {v['mesh_mean']:7.3f}")


if __name__ == '__main__':
    main()
