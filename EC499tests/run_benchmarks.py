#!/usr/bin/env python3
"""Typed orchestration entry point for all benchmark suites."""

import argparse
import os

from benchmark_routing_algorithms import run_routing_tournament
from stress_test_load_balancer import run_stress_tests
from stress_test_blind_topologies import run_blind_topology_stress_tests
from evaluate_unseen_topologies import run_unseen_topology_evaluation

import config  # importable once the benchmark modules have set up sys.path


def main():
    parser = argparse.ArgumentParser(description="Run the EC499 benchmark and stress suites")
    parser.add_argument('--model-path')
    parser.add_argument('--plots-dir')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--topologies', nargs='+')
    parser.add_argument('--tournament-json')
    parser.add_argument('--stress-json')
    parser.add_argument('--blind-json')
    parser.add_argument('--samples', type=int, default=100)
    parser.add_argument('--burst-flows', type=int, default=500)
    parser.add_argument('--unseen-json')
    parser.add_argument('--unseen-count', type=int, default=10)
    parser.add_argument('--heavy-json', default=os.path.join(config.LOGS_DIR, 'heavy_load_tournament_results.json'))
    args = parser.parse_args()

    run_routing_tournament(
        model_path=args.model_path, json_path=args.tournament_json,
        plots_dir=args.plots_dir, topologies=args.topologies, seed=args.seed,
    )
    # Heavy-flow protocol: fewer, much larger flows (HEAVY_PROTOCOL_*), same fabrics and jam.
    run_routing_tournament(
        model_path=args.model_path, json_path=args.heavy_json, plots_dir=args.plots_dir,
        topologies=args.topologies, seed=args.seed, generate_plots=False,
        flow_count=config.HEAVY_PROTOCOL_FLOWS, demand_range=config.HEAVY_PROTOCOL_DEMAND_MBPS,
    )
    run_stress_tests(
        model_path=args.model_path, json_path=args.stress_json,
        plots_dir=args.plots_dir, n_samples=args.samples,
        n_burst=args.burst_flows, seed=args.seed,
    )
    run_blind_topology_stress_tests(
        model_path=args.model_path, json_path=args.blind_json,
        plots_dir=args.plots_dir, topologies=args.topologies,
        burst_flows=args.burst_flows, seed=args.seed,
    )
    run_unseen_topology_evaluation(
        model_path=args.model_path, json_path=args.unseen_json, plots_dir=args.plots_dir,
        count=args.unseen_count, workload_seed=args.seed,
    )


if __name__ == '__main__':
    main()
