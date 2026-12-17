#!/usr/bin/env python3
"""Analyse the fast-failover run (V4_PROTOCOL.md amendment 6) with the pre-registered rules.

Reads logs/failover_ff/<run>/summary.json (latest full run unless --run is given) and writes
logs/failover_ff/failover_analysis.json.
"""
import argparse
import json
import statistics
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ROOT = BASE / "logs" / "failover_ff"


def latest_run():
    runs = sorted(p for p in ROOT.glob("failover_*_seed*") if (p / "summary.json").exists())
    if not runs:
        raise SystemExit("no full run found in logs/failover_ff/")
    return runs[-1]


def summarise(rows):
    ok = [r for r in rows if r.get("status") == "success"]
    intr = [r["interruption_s"] for r in ok]
    out = {
        "n": len(rows), "successful": len(ok),
        "not_successful": {r["trial"]: r.get("status") for r in rows if r.get("status") != "success"},
        "recovered": sum(bool(r.get("recovered")) for r in ok),
        "recovered_within_1s": sum(bool(r.get("recovered")) and r["interruption_s"] <= 1.0 for r in ok),
        "ff_group_found": sum(bool(r.get("ff_group_found")) for r in rows),
        "interruption_s": {"median": statistics.median(intr), "min": min(intr), "max": max(intr)} if intr else None,
        "pre_cut_mean_mbps": round(statistics.mean(r["pre_cut_mean_mbps"] for r in ok), 2) if ok else None,
        "last5_mean_mbps": round(statistics.mean(r["last5_mean_mbps"] for r in ok), 2) if ok else None,
    }
    d = [r["delivered_pct"] for r in ok if r.get("delivered_pct") is not None]
    if d:
        out["delivered_pct"] = {"median": statistics.median(d), "min": min(d), "max": max(d)}
    return out


DPID = {"e0_0": 301, "a0_0": 201, "a0_1": 202, "c1": 101, "c2": 102, "c3": 103, "c4": 104}
PATH_RE = r"\[([0-9, ]+)\]"


def _uses(path, edge):
    return any((path[i], path[i + 1]) in (edge, edge[::-1]) for i in range(len(path) - 1))


def diagnostics(run, trials):
    """Found after the run (not pre-registered): reverse-path effect on TCP and the role of re-optimisation."""
    import re
    rev_rows, rec_rows = [], []
    for r in trials:
        if r.get("status") != "success" or r["secondary"]:
            continue
        log = (BASE / r["raw_directory"] / "controller.log").read_text(errors="replace")
        a, b = r["path_state"]["cut"]
        edge = (DPID[a], DPID[b])
        rev = re.findall(r"routing 10\.0\.8\.2 -> 10\.0\.1\.1 via path: " + PATH_RE, log)
        rev_path = [int(x) for x in rev[-1].split(",")] if rev else []
        moves = re.findall(r"\[Reroute\] Policy=\S+ 10\.0\.1\.1 -> 10\.0\.8\.2 at [0-9.]+ Mbps: " + PATH_RE + " -> " + PATH_RE, log)
        if r["ff"] and r["cut"] == "A" and r["protocol"] == "tcp":
            rev_rows.append({"trial": r["trial"], "recovered": r["recovered"], "reverse_path_uses_cut_link": _uses(rev_path, edge)})
        protected = r["ff"] and r["cut"] == "A"
        if r["recovered"] and not protected:
            rec_rows.append({"trial": r["trial"], "interruption_s": r["interruption_s"], "reroutes": len(moves),
                             "final_path_uses_cut_link": _uses([int(x) for x in moves[-1][1].split(",")], edge) if moves else None})
    return {
        "note": "found after the run; see V4_PROTOCOL.md amendment 6, Result",
        "ff_on_cut_A_tcp_reverse_path": rev_rows,
        "tcp_stall_iff_reverse_path_uses_cut_link": all(x["recovered"] != x["reverse_path_uses_cut_link"] for x in rev_rows),
        "unprotected_recoveries": rec_rows,
        "unprotected_recoveries_all_after_reroute": all(x["reroutes"] > 0 for x in rec_rows),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path)
    a = ap.parse_args()
    run = a.run or latest_run()
    trials = json.loads((run / "summary.json").read_text())["trials"]
    groups = {}
    for r in trials:
        key = f"{'ff_on' if r['ff'] else 'ff_off'}/cut_{r['cut']}/{r['protocol']}" + ("/late" if r["secondary"] else "")
        groups.setdefault(key, []).append(r)
    summ = {k: summarise(v) for k, v in sorted(groups.items())}

    def g(k):
        return summ.get(k, {"n": 0, "recovered": 0, "recovered_within_1s": 0})
    e1 = g("ff_on/cut_A/udp")
    e2 = [g("ff_off/cut_A/udp"), g("ff_off/cut_A/tcp")]
    e3 = [g(f"{f}/cut_B/{p}") for f in ("ff_on", "ff_off") for p in ("udp", "tcp")]
    verdicts = {
        "E1_ff_protects_first_link": {
            "rule": "FF on + cut A recovers within 1 s in at least 9 of 10 UDP trials",
            "observed": f"{e1['recovered_within_1s']} of {e1['n']}",
            "met": e1["recovered_within_1s"] >= 9},
        "E2_no_recovery_without_ff": {
            "rule": "FF off + cut A does not recover",
            "observed": f"{sum(x['recovered'] for x in e2)} of {sum(x['n'] for x in e2)} recovered",
            "met": sum(x["recovered"] for x in e2) == 0},
        "E3_no_recovery_for_downstream_cut": {
            "rule": "cut B does not recover with FF on or off",
            "observed": f"{sum(x['recovered'] for x in e3)} of {sum(x['n'] for x in e3)} recovered",
            "met": sum(x["recovered"] for x in e3) == 0},
    }
    out = {"run": str(run.relative_to(BASE)), "protocol": "EC499tests/V4_PROTOCOL.md amendment 6",
           "conditions": summ, "pre_registered_expectations": verdicts,
           "post_hoc_diagnostics": diagnostics(run, trials)}
    (ROOT / "failover_analysis.json").write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
