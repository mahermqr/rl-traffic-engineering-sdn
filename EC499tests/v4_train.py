#!/usr/bin/env python3
"""
v4 steps 2-3 (V4_PROTOCOL.md, amendment 1): train D3QN-v4 on the strong-planner data and select the
deployed model on the VALIDATION set only (workload seed 7, five fabrics + validation meshes 1001-1005,
standard and heavy protocols; score = mean cost / best of WSP and LLR on the same instance, as in v3).

Outputs: models/v4/seed{n}.pth, models/dqn_router_v4.pth (selected), logs/v4_dev/v4_training.json.
"""
import argparse
import glob
import hashlib
import json
import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for sub in ('', 'controller', 'agent', 'topology', 'EC499tests'):
    p = os.path.join(BASE_DIR, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np
import torch

import config
from benchmark_evaluation import _protocols, _validation_instances, _validation_reference, VALIDATION_WORKLOAD_SEED
from benchmark_routing_algorithms import generate_flow_specs
from dqn_router import DQNRoutingAgent, DuelingQNetwork
from evaluate_foresight_headroom import _fresh_state, _place
from policy_selector import select_dqn_path
from topology_library import get_topology
from v4_policy import ACTIONS, INPUT_SIZE, V4Policy, build_input, symlog

DATA_DIR = os.path.join(BASE_DIR, 'logs', 'v4_dev', 'planner_data')
FABRICS = ['tree', 'fattree', 'abilene', 'nsfnet', 'spineleaf']
TAUS = [0.0, 0.25, 0.5, 1.0]          # fixed in V4_PROTOCOL.md amendment 1


def load_data():
    X, Y, M, G, groups = [], [], [], [], []
    for path in sorted(glob.glob(os.path.join(DATA_DIR, '*.jsonl'))):
        with open(path) as f:
            inst = json.loads(f.readline())
        for r in inst['records']:
            n, g = r['n'], r['greedy']
            X.append(build_input(r['state'], g))
            y = np.zeros(ACTIONS, dtype=np.float32)
            m = np.zeros(ACTIONS, dtype=np.float32)
            for a in range(min(n, ACTIONS)):
                y[a] = symlog(r['adv'][a])
                m[a] = 1.0 if a != g else 0.0
            Y.append(y); M.append(m); G.append(g); groups.append(inst['tag'])
    return (np.asarray(X, np.float32), np.asarray(Y, np.float32), np.asarray(M, np.float32),
            np.asarray(G, np.int64), groups)


def train_seed(seed, X, Y, M, G, groups, epochs=80, patience=10):
    torch.manual_seed(seed); np.random.seed(seed)
    hold = np.array([int(hashlib.md5(t.encode()).hexdigest(), 16) % 10 == 0 for t in groups])
    tr, ho = ~hold, hold
    net = DuelingQNetwork(state_size=INPUT_SIZE, action_size=ACTIONS)
    opt = torch.optim.Adam(net.parameters(), lr=1e-3, weight_decay=1e-5)
    Xt, Yt, Mt, Gt = (torch.from_numpy(a) for a in (X, Y, M, G))

    def loss_on(idx):
        pred = net(Xt[idx])
        rel = pred - pred.gather(1, Gt[idx].unsqueeze(1))
        return (((rel - Yt[idx]) ** 2) * Mt[idx]).sum() / Mt[idx].sum().clamp(min=1.0)

    tr_idx, ho_idx = np.where(tr)[0], np.where(ho)[0]
    best, best_state, bad = float('inf'), None, 0
    for ep in range(epochs):
        net.train()
        perm = np.random.permutation(tr_idx)
        for k in range(0, len(perm), 256):
            opt.zero_grad(); loss = loss_on(torch.from_numpy(perm[k:k + 256])); loss.backward(); opt.step()
        net.eval()
        with torch.no_grad():
            h = float(loss_on(torch.from_numpy(ho_idx)))
        if h < best - 1e-5:
            best, best_state, bad = h, {k: v.clone() for k, v in net.state_dict().items()}, 0
        else:
            bad += 1
            if bad >= patience:
                break
    net.load_state_dict(best_state)
    return net, {'holdout_mse': round(best, 5), 'epochs': ep + 1, 'train_samples': int(tr.sum()), 'holdout_samples': int(ho.sum())}


def validation_instances():
    inst = []
    for proto_i, proto in enumerate(_protocols()):
        demand = proto.get('demand_range', (3.0, 7.0)); count = proto.get('flow_count', 150)
        for key in FABRICS:
            g, meta = get_topology(key)
            inst.append((proto_i, key, g, meta, demand, count))
        for key, _, g, meta in _validation_instances():
            inst.append((proto_i, key, g, meta, demand, count))
    return inst


def run(policy, key, g, meta, demand, count, seed=VALIDATION_WORKLOAD_SEED):
    flows = generate_flow_specs(meta.get('edge_nodes', list(g.nodes())), len(g), seed=seed, count=count, demand_range=demand)
    sm = _fresh_state(key, g, meta)
    costs, dev = [], 0
    for i, (src, dst, mbps, _) in enumerate(flows):
        cands = sm.get_candidate_paths(src, dst, k=4)
        if not cands:
            continue
        path, d = policy(sm, src, dst, cands, mbps)
        dev += d
        costs.append(_place(sm, i, path, flows[i]))
    return float(np.mean(costs)), dev


def greedy_policy(sm, src, dst, cands, mbps):
    return sm.greedy_min_cost_path(cands, mbps), 0


def make_v3_policy():
    agent = DQNRoutingAgent()
    agent.load(config.DEFAULT_MODEL_PATH)

    def pol(sm, src, dst, cands, mbps):
        d = select_dqn_path(agent, sm, src, dst, candidate_paths=cands, demand_mbps=mbps, mode='pure')
        return d['path'], 0
    return pol


def make_v4_policy(v4):
    def pol(sm, src, dst, cands, mbps):
        d = v4.select(sm, src, dst, candidate_paths=cands, demand_mbps=mbps)
        return d['path'], int(d['deviated'])
    return pol


def score(policy, insts, ref_flat):
    ratios, costs, devs = [], [], 0
    for (proto_i, key, g, meta, demand, count), ref in zip(insts, ref_flat):
        c, d = run(policy, key, g, meta, demand, count)
        costs.append(round(c, 5)); devs += d
        ratios.append(c / max(1e-9, ref))
    return float(np.mean(ratios)), costs, devs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--seeds', nargs='+', type=int, default=[1, 2, 3, 4, 5])
    ap.add_argument('--tag', default='v4', help="'v4' (original run) or 'v5' (retraining on the full teacher data)")
    a = ap.parse_args()
    t0 = time.time()
    X, Y, M, G, groups = load_data()
    print(f"data: {len(X)} decisions from {len(set(groups))} instances; "
          f"targets with advantage > 0: {int(((Y > 0) & (M > 0)).sum())}", flush=True)
    insts = validation_instances()
    ref = _validation_reference(VALIDATION_WORKLOAD_SEED)
    ref_flat = [v for proto in ref for part in proto for v in part]
    assert len(ref_flat) == len(insts)
    out = {'data': {'decisions': int(len(X)), 'instances': len(set(groups))}, 'runs': [], 'references': {}}
    for name, pol in (('Greedy (Min Cost)', greedy_policy), ('D3QN v3 (deployed)', make_v3_policy())):
        s, costs, _ = score(pol, insts, ref_flat)
        out['references'][name] = {'validation_score': round(s, 4), 'costs': costs}
        print(f"[ref] {name:<20} validation score {s:.4f}", flush=True)
    os.makedirs(os.path.join(BASE_DIR, 'models', a.tag), exist_ok=True)
    for seed in a.seeds:
        net, info = train_seed(seed, X, Y, M, G, groups)
        path = os.path.join(BASE_DIR, 'models', a.tag, f'seed{seed}.pth')
        torch.save({'state_dict': net.state_dict(), 'seed': seed, 'tau': 0.0, 'input_size': INPUT_SIZE, **info}, path)
        for tau in TAUS:
            v4 = V4Policy(path, tau=tau)
            s, costs, devs = score(make_v4_policy(v4), insts, ref_flat)
            out['runs'].append({'seed': seed, 'tau': tau, 'validation_score': round(s, 4), 'deviations': devs,
                                'costs': costs, **info})
            print(f"[v4] seed {seed} tau {tau:<4} validation score {s:.4f} ({devs} deviations) "
                  f"holdout mse {info['holdout_mse']}  [{time.time() - t0:.0f}s]", flush=True)
    best = min(out['runs'], key=lambda r: r['validation_score'])
    sel = torch.load(os.path.join(BASE_DIR, 'models', a.tag, f"seed{best['seed']}.pth"), weights_only=False)
    sel['tau'] = best['tau']
    sel['selected_on'] = 'validation score (workload seed 7, fabrics + meshes 1001-1005, both protocols)'
    torch.save(sel, os.path.join(BASE_DIR, 'models', f'dqn_router_{a.tag}.pth'))
    out['selected'] = {'seed': best['seed'], 'tau': best['tau'], 'validation_score': best['validation_score']}
    if a.tag != 'v4':  # amendment 3c: replacement decided on validation only, before the test is run
        prev = json.load(open(os.path.join(BASE_DIR, 'logs', 'v4_dev', 'v4_training.json')))['selected']
        out['current_final_model'] = prev
        out['replaces_current_final_model'] = bool(best['validation_score'] < prev['validation_score'])
    out['runtime_s'] = round(time.time() - t0, 1)
    with open(os.path.join(BASE_DIR, 'logs', 'v4_dev', f'{a.tag}_training.json'), 'w') as f:
        json.dump(out, f, indent=2)
    print('selected:', out['selected'])


if __name__ == '__main__':
    main()
