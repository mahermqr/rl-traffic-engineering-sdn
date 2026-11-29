#!/usr/bin/env python3
"""
Multi-seed training study and model deployment (EC499).

Trains one D3QN router per (gamma, seed) pair with the standard trainer
(``benchmark_evaluation.py``), scores every resulting model on the held-out
*test* workload (tournament seed 42), and writes ``logs/multiseed_summary.json``.

Model selection never looks at test results: the deployed checkpoint is the
run with the lowest *validation* cost (workload seed 7) reported by its own
trainer.  Test numbers for every run are reported so seed-to-seed variance is
visible.

Usage:
    python train_multiseed.py --gammas 0 0.9 --seeds 1 2 3 4 5 --episodes 1000 --jobs 3 --deploy
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

_CURR_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(_CURR_DIR)
for _p in (BASE_DIR, os.path.join(BASE_DIR, 'agent'), os.path.join(BASE_DIR, 'controller'),
           os.path.join(BASE_DIR, 'topology'), _CURR_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import numpy as np

import config

TEST_WORKLOAD_SEED = 42


def _run_dir(out_dir, gamma, seed):
    return os.path.join(out_dir, f"gamma{gamma:g}_seed{seed}")


def train_one(gamma, seed, episodes, out_dir):
    run_dir = _run_dir(out_dir, gamma, seed)
    os.makedirs(run_dir, exist_ok=True)
    if os.path.exists(os.path.join(run_dir, 'eval.json')) and os.path.exists(os.path.join(run_dir, 'model.pth')):
        return run_dir  # resume: already trained
    env = dict(os.environ, OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    cmd = [sys.executable, os.path.join(_CURR_DIR, 'benchmark_evaluation.py'),
           '--episodes', str(episodes), '--seed', str(seed), '--gamma', str(gamma),
           '--model-path', os.path.join(run_dir, 'model.pth'),
           '--csv-path', os.path.join(run_dir, 'training_metrics.csv'),
           '--output-json', os.path.join(run_dir, 'eval.json'),
           '--plots-dir', run_dir]
    with open(os.path.join(run_dir, 'train.log'), 'w') as log:
        subprocess.run(cmd, cwd=_CURR_DIR, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
    return run_dir


def unseen_cost(model_path=None, baselines=False):
    """Mean routing cost on the unseen test meshes (topology seeds 1..10, workload seed 42)."""
    from benchmark_routing_algorithms import run_routing_tournament
    from evaluate_unseen_topologies import build_unseen_topologies
    algos = None if baselines else ['DQN (Ours)']
    data = run_routing_tournament(model_path=model_path, seed=TEST_WORKLOAD_SEED, algorithms=algos,
                                  generate_plots=False, verbose=False, save_json=False,
                                  custom_topologies=build_unseen_topologies(10, 1))
    return {a: float(np.mean(v)) for a, v in data['routing_cost'].items()}


def test_metrics(model_path, baselines=False):
    from benchmark_routing_algorithms import run_routing_tournament
    algos = None if baselines else ['DQN (Ours)']
    data = run_routing_tournament(model_path=model_path, seed=TEST_WORKLOAD_SEED, algorithms=algos,
                                  generate_plots=False, verbose=False, save_json=False)
    metrics = ['routing_cost', 'bottleneck_util', 'latency_ms', 'jitter_ms', 'packet_loss_pct', 'jains_fairness']
    return {a: {m: float(np.mean(data[m][a])) for m in metrics} for a in data['routing_cost']}


def main():
    parser = argparse.ArgumentParser(description="Multi-seed D3QN training study")
    parser.add_argument('--gammas', type=float, nargs='+', default=[0.0, 0.9])
    parser.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3, 4, 5])
    parser.add_argument('--episodes', type=int, default=1000)
    parser.add_argument('--jobs', type=int, default=3)
    parser.add_argument('--out-dir', default=os.path.join(config.LOGS_DIR, 'training_runs'))
    parser.add_argument('--summary-json', default=os.path.join(config.LOGS_DIR, 'multiseed_summary.json'))
    parser.add_argument('--deploy', action='store_true',
                        help='copy the best-validation run to the default model/metrics paths')
    args = parser.parse_args()

    jobs = [(g, s) for g in args.gammas for s in args.seeds]
    print(f"[multiseed] training {len(jobs)} runs ({args.jobs} in parallel), {args.episodes} episodes each")
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        futures = {pool.submit(train_one, g, s, args.episodes, args.out_dir): (g, s) for g, s in jobs}
        for fut in futures:
            g, s = futures[fut]
            fut.result()
            print(f"  trained gamma={g:g} seed={s}")

    runs = []
    for g, s in jobs:
        run_dir = _run_dir(args.out_dir, g, s)
        with open(os.path.join(run_dir, 'eval.json')) as f:
            ev = json.load(f)
        test = test_metrics(os.path.join(run_dir, 'model.pth'))['DQN (Ours)']
        test['unseen_routing_cost'] = unseen_cost(os.path.join(run_dir, 'model.pth'))['DQN (Ours)']
        runs.append({'gamma': g, 'seed': s, 'run_dir': os.path.relpath(run_dir, BASE_DIR),
                     'best_validation_cost': ev['best_validation_cost'], 'best_episode': ev['best_episode'],
                     'test': {k: round(v, 4) for k, v in test.items()}})
        print(f"  gamma={g:g} seed={s}: val {ev['best_validation_cost']:.4f} | test cost {test['routing_cost']:.3f} "
              f"| unseen cost {test['unseen_routing_cost']:.3f}")

    summary = {}
    for g in args.gammas:
        rs = [r for r in runs if r['gamma'] == g]
        costs = np.array([r['test']['routing_cost'] for r in rs])
        entry = {'n': len(rs),
                 'routing_cost_mean': round(float(costs.mean()), 4),
                 'routing_cost_std': round(float(costs.std(ddof=1)) if len(rs) > 1 else 0.0, 4),
                 'validation_cost_mean': round(float(np.mean([r['best_validation_cost'] for r in rs])), 4)}
        for m in ('bottleneck_util', 'latency_ms', 'jitter_ms', 'packet_loss_pct', 'jains_fairness', 'unseen_routing_cost'):
            vals = np.array([r['test'][m] for r in rs])
            entry[f'{m}_mean'] = round(float(vals.mean()), 4)
            entry[f'{m}_std'] = round(float(vals.std(ddof=1)) if len(rs) > 1 else 0.0, 4)
        summary[f"gamma={g:g}"] = entry

    baselines = test_metrics(os.path.join(_run_dir(args.out_dir, *jobs[0]), 'model.pth'), baselines=True)
    baselines.pop('DQN (Ours)', None)
    unseen_base = unseen_cost(os.path.join(_run_dir(args.out_dir, *jobs[0]), 'model.pth'), baselines=True)
    for a in baselines:
        baselines[a]['unseen_routing_cost'] = unseen_base.get(a)
    best = min(runs, key=lambda r: r['best_validation_cost'])

    result = {
        'protocol': {
            'training': 'benchmark_evaluation.run_full_training (sequential closed-loop MDP)',
            'episodes_per_run': args.episodes,
            'model_selection': ('lowest validation score: mean cost ratio to the best load-aware heuristic on the '
                                '5 reference fabrics + 5 validation meshes under the standard and heavy-flow '
                                'workloads (workload seed 7, mesh seeds 1001-1005); '
                                'test data (workload seed 42, mesh seeds 1-10) never used for selection'),
            'selection_history': ('an earlier study selected on the 5 fabrics only; it deployed a model that '
                                  'generalised worse to unseen meshes, so validation meshes were added. That study is '
                                  'archived in archive/study_fabric_only_validation/. A second study trained only on '
                                  '1.5-20 Mbps flows and validated only on the light workload; packet-level tests '
                                  'carry much larger flows, so heavy flows were added to training and validation. '
                                  'Its models and results are archived in archive/v1_light_demand_results/. A third study (v2) '
                                  'had no post-placement cost feature in the state; a greedy minimum-cost baseline, added '
                                  'afterwards, matched or beat it on validation data, so the feature was added and every '
                                  'model retrained (v3). Its models and results are archived in archive/v2_no_cost_feature/. '
                                  'Because the test data above had been looked at during these revisions, a fresh test set '
                                  '(workload seed 2031, mesh seeds 11-20) was fixed before v3 training '
                                  '(EC499tests/evaluate_fresh_test.py)'),
            'test_workload_seed': TEST_WORKLOAD_SEED,
        },
        'runs': runs,
        'summary': summary,
        'baselines_test': {a: {k: round(v, 4) for k, v in m.items()} for a, m in baselines.items()},
        'deployed': {'gamma': best['gamma'], 'seed': best['seed'], 'run_dir': best['run_dir'],
                     'best_validation_cost': best['best_validation_cost'], 'test': best['test']},
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.summary_json)), exist_ok=True)
    with open(args.summary_json, 'w') as f:
        json.dump(result, f, indent=2)
    print(f"[multiseed] summary written to {args.summary_json}")
    for k, v in summary.items():
        print(f"  {k}: test cost {v['routing_cost_mean']:.3f} ± {v['routing_cost_std']:.3f} (n={v['n']})")
    best_base = min(baselines, key=lambda a: baselines[a]['routing_cost'])
    print(f"  best baseline {best_base}: {baselines[best_base]['routing_cost']:.3f}")
    print(f"  deployed: gamma={best['gamma']:g} seed={best['seed']} (validation {best['best_validation_cost']:.3f})")

    if args.deploy:
        src = os.path.join(BASE_DIR, best['run_dir'])
        shutil.copy2(os.path.join(src, 'model.pth'), config.DEFAULT_MODEL_PATH)
        shutil.copy2(os.path.join(src, 'eval.json'), config.EVALUATION_RESULTS_PATH)
        shutil.copy2(os.path.join(src, 'training_metrics.csv'), config.METRICS_CSV_PATH)
        plot = os.path.join(src, 'dqn_te_training_convergence.png')
        if os.path.exists(plot):
            shutil.copy2(plot, os.path.join(config.PLOTS_DIR, 'dqn_te_training_convergence.png'))
        print(f"[multiseed] deployed {best['run_dir']} -> {config.DEFAULT_MODEL_PATH}")


if __name__ == '__main__':
    main()
