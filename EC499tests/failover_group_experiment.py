#!/usr/bin/env python3
"""Packet-level test of the OpenFlow fast-failover groups (V4_PROTOCOL.md, amendment 6).

Mininet Fat-Tree, deployed routing configuration (final D3QN), one flow h1 -> h16, no background traffic.
Factors: fast-failover on/off x cut location (A = first link of the flow's path, watched by the FF group;
B = the next link, aggregation -> core) x UDP (20 Mbps) / TCP x 10 replicates, plus a secondary condition
(FF on, cut A, UDP, late cut at 25 s of 35 s). The cut link is read from the installed OpenFlow state.
The receiver reports every 0.1 s; every raw file is kept in logs/failover_ff/<run>/.

    sudo env PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 failover_group_experiment.py \
        --controller-command ../.venv-controller/bin/python
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reproduce_mininet_packet_experiment import (  # noqa: E402
    BASE_DIR, atomic_json, command_version, controller_environment, display_path, require_environment,
    sha256_file, stop_process, utc_stamp, wait_for_port,
)

OUT_ROOT = BASE_DIR / "logs" / "failover_ff"
SRC, DST, INGRESS = "h1", "h16", "e0_0"
UDP_RATE = 20.0
BIN = 0.1
MODEL = BASE_DIR / "models" / "dqn_router_v5.pth"


def conditions(seed: int) -> list[dict]:
    rows = []
    for ff in (True, False):
        for cut in ("A", "B"):
            for proto in ("udp", "tcp"):
                for r in range(1, 11):
                    rows.append(dict(ff=ff, cut=cut, protocol=proto, replicate=r, cut_at=8.0, duration=20,
                                     secondary=False))
    for r in range(1, 11):
        rows.append(dict(ff=True, cut="A", protocol="udp", replicate=r, cut_at=25.0, duration=35, secondary=True))
    random.Random(seed).shuffle(rows)
    return rows


def ofctl(switch, what: str) -> str:
    return switch.cmd(f"ovs-ofctl -O OpenFlow13 --no-names {what} {switch.name}")


def flow_action(switch, src_ip: str, dst_ip: str) -> str | None:
    """Actions of the highest-priority entry matching this flow's IPv4 source and destination."""
    best = None
    for line in ofctl(switch, "dump-flows").splitlines():
        if f"nw_src={src_ip}" in line and f"nw_dst={dst_ip}" in line:
            pr = int(re.search(r"priority=(\d+)", line).group(1)) if "priority=" in line else 0
            act = line.split("actions=", 1)[1].strip() if "actions=" in line else ""
            if best is None or pr > best[0]:
                best = (pr, act)
    return best[1] if best else None


def neighbour(switch, port: int) -> str | None:
    for intf in switch.intfList():
        if switch.ports.get(intf) == port and intf.link:
            other = intf.link.intf1 if intf.link.intf2 is intf else intf.link.intf2
            return other.node.name
    return None


def find_cut(net, cut: str, src_ip: str, dst_ip: str) -> dict:
    """Read the flow's path from OpenFlow state and return the link to cut."""
    ing = net.get(INGRESS)
    act = flow_action(ing, src_ip, dst_ip)
    info = {"ingress_action": act, "group": None}
    if act is None:
        return {**info, "error": "no flow entry at the ingress switch"}
    m = re.search(r"group:(\d+)", act)
    if m:
        gid = m.group(1)
        line = next((x for x in ofctl(ing, "dump-groups").splitlines() if f"group_id={gid}," in x), "")
        info["group"] = line.strip()
        watch = re.findall(r"watch_port:(\d+)", line)
        if not watch:
            return {**info, "error": "FF group without watch_port"}
        port = int(watch[0])
    else:
        m = re.search(r"output:(\d+)", act)
        if not m:
            return {**info, "error": f"unparsed ingress action {act}"}
        port = int(m.group(1))
    first = neighbour(ing, port)
    info.update(first_hop_port=port, first_hop=first)
    if cut == "A":
        return {**info, "cut": [INGRESS, first]}
    sw = net.get(first)
    act2 = flow_action(sw, src_ip, dst_ip)
    info["second_action"] = act2
    m = re.search(r"output:(\d+)", act2 or "")
    if not m:
        return {**info, "error": f"no output action at {first}: {act2}"}
    return {**info, "cut": [first, neighbour(sw, int(m.group(1)))]}


def timeline(server_csv: str, duration: float) -> list[float]:
    """Received Mbps per 0.1 s bin from the iperf receiver; bins with no report count as zero."""
    bins = [0.0] * int(round(duration / BIN))
    for line in server_csv.splitlines():
        try:
            row = next(csv.reader([line]))
        except csv.Error:
            continue
        if len(row) < 9 or "-" not in row[6]:
            continue
        a, b = (float(x) for x in row[6].split("-"))
        if b - a > 1.5 * BIN:
            continue                                  # summary line
        i = int(round(a / BIN))
        if 0 <= i < len(bins):
            bins[i] += float(row[8]) / 1e6
    return bins


def score(bins: list[float], cut_at: float, duration: float, protocol: str) -> dict:
    c = int(round(cut_at / BIN))
    pre = bins[max(0, c - 50):c]
    ref = UDP_RATE if protocol == "udp" else (sum(pre) / len(pre) if pre else 0.0)
    after = bins[c:]
    low = [x < 0.5 * ref for x in after]
    last = bins[-50:]
    last_mean = sum(last) / len(last)
    first_ok = next((i for i, bad in enumerate(low) if not bad), None)
    return {
        "reference_mbps": round(ref, 3),
        "pre_cut_mean_mbps": round(sum(pre) / len(pre), 3) if pre else None,
        "interruption_s": round(sum(low) * BIN, 1),
        "first_good_bin_after_cut_s": None if first_ok is None else round(first_ok * BIN, 1),
        "last5_mean_mbps": round(last_mean, 3),
        "recovered": last_mean >= (0.9 if protocol == "udp" else 0.5) * ref if ref > 0 else False,
        "delivered_pct": round(100 * sum(bins) * BIN / (UDP_RATE * duration), 2) if protocol == "udp" else None,
    }


def run_trial(run_dir: Path, idx: int, cond: dict, controller_command: Path, of_port: int, rest_port: int) -> dict:
    from mininet.link import TCLink
    from mininet.log import setLogLevel
    from mininet.net import Mininet
    from mininet.node import OVSSwitch, RemoteController
    from topology.mininet_topo import FatTreeTopology
    sys.path.insert(0, str(BASE_DIR / "controller"))
    from link_specs import mininet_link_specs

    tag = f"{idx:03d}_{'ff' if cond['ff'] else 'noff'}_{cond['cut']}_{cond['protocol']}" + ("_late" if cond["secondary"] else "")
    d = run_dir / tag
    d.mkdir(parents=True)
    result = {**cond, "trial": tag, "started_utc": utc_stamp(), "raw_directory": display_path(d)}
    setLogLevel("warning")
    topo = FatTreeTopology()
    spec = d / "link_specs.json"
    atomic_json(spec, mininet_link_specs(topo))
    env = controller_environment("d3qn_final", of_port, rest_port, spec)
    env.update(SDN_ENABLE_FAST_FAILOVER="true" if cond["ff"] else "false", SDN_V4_MODEL_PATH=str(MODEL),
               SDN_HANDLE_LINK_DOWN="false", SDN_D3QN_LOAD_GUARD="false")   # the controller as tested in amendment 6
    log = (d / "controller.log").open("w")
    ctl = net = srv = cli = None
    try:
        ctl = subprocess.Popen([str(controller_command), str(BASE_DIR / "scripts" / "ryu_manager_compat.py"),
                                str(BASE_DIR / "controller" / "main_controller.py"), "--observe-links",
                                "--ofp-tcp-listen-port", str(of_port)],
                               cwd=BASE_DIR, env=env, stdout=log, stderr=subprocess.STDOUT, text=True)
        wait_for_port("127.0.0.1", of_port, ctl)
        net = Mininet(topo=topo, switch=OVSSwitch, link=TCLink, autoSetMacs=True, autoStaticArp=True,
                      controller=lambda name: RemoteController(name, ip="127.0.0.1", port=of_port))
        net.start()
        time.sleep(4.0)
        h1, h16 = net.get(SRC), net.get(DST)
        # unscored warm-up, as in the earlier runs: installs the policy's path
        w = h16.popen(["iperf", "-s", "-p", "5099", "-y", "C"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(0.5)
        (d / "warmup_client.csv").write_text(h1.cmd(f"iperf -c {h16.IP()} -p 5099 -t 2 -y C"))
        stop_process(w, timeout=2)
        time.sleep(0.5)

        proto, dur = cond["protocol"], cond["duration"]
        sargs = ["iperf", "-s", "-p", "5201", "-i", str(BIN), "-y", "C"]
        cargs = ["iperf", "-c", h16.IP(), "-p", "5201", "-t", str(dur), "-y", "C"]
        if proto == "udp":
            sargs.insert(2, "-u")
            cargs[3:3] = ["-u", "-b", f"{UDP_RATE:g}M"]   # after the destination address
        srv = h16.popen(sargs, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(0.5)
        t0 = time.monotonic()
        cli = h1.popen(cargs, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(max(0.0, cond["cut_at"] - 1.5 - (time.monotonic() - t0)))
        found = find_cut(net, cond["cut"], h1.IP(), h16.IP())
        result["path_state"] = found
        before = {n: ofctl(net.get(n), "dump-flows") for n in (INGRESS,) + tuple(x for x in found.get("cut", []) if x)}
        (d / "ovs_before_cut.json").write_text(json.dumps({**before, "groups": ofctl(net.get(INGRESS), "dump-groups")}, indent=1))
        time.sleep(max(0.0, cond["cut_at"] - (time.monotonic() - t0)))
        if "cut" in found and None not in found["cut"]:
            net.configLinkStatus(found["cut"][0], found["cut"][1], "down")
            result["cut_at_actual_s"] = round(time.monotonic() - t0, 3)
        try:
            out, _ = cli.communicate(timeout=dur + 8)
        except subprocess.TimeoutExpired:
            stop_process(cli, timeout=2)
            out = (cli.stdout.read() if cli.stdout else "") + "\n#client timed out\n"
        time.sleep(1.0)
        stop_process(srv, timeout=2)
        sout = srv.stdout.read() if srv.stdout else ""
        (d / "iperf_client.csv").write_text(out)
        (d / "iperf_server.csv").write_text(sout)
        after = {n: ofctl(net.get(n), "dump-flows") for n in (INGRESS,) + tuple(x for x in found.get("cut", []) if x)}
        (d / "ovs_after_cut.json").write_text(json.dumps({**after, "groups": ofctl(net.get(INGRESS), "dump-groups")}, indent=1))
        bins = timeline(sout, dur)
        (d / "timeline_mbps.json").write_text(json.dumps(bins))
        result.update(score(bins, result.get("cut_at_actual_s", cond["cut_at"]), dur, proto))
        result["ff_group_found"] = bool(found.get("group"))
        result["status"] = "success" if "cut_at_actual_s" in result else "no_cut"
        if "error" in found:
            result["status"] = "path_not_found"
    except Exception as exc:  # recorded, never hidden
        result.update(status="error", error=f"{type(exc).__name__}: {exc}")
    finally:
        for p in (cli, srv):
            stop_process(p, timeout=2)
        if net is not None:
            net.stop()
        stop_process(ctl)
        log.close()
        subprocess.run(["mn", "-c"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    result["completed_utc"] = utc_stamp()
    atomic_json(d / "result.json", result)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--controller-command", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=2071)
    ap.add_argument("--of-port", type=int, default=6700)
    ap.add_argument("--rest-port", type=int, default=8200)
    ap.add_argument("--limit", type=int, default=None, help="run only the first N trials (smoke test)")
    args = ap.parse_args()
    cc = Path(os.path.abspath(args.controller_command.expanduser()))
    require_environment(cc, dry_run=False)
    conds = conditions(args.seed)[: args.limit]
    run_dir = OUT_ROOT / (f"smoke_{utc_stamp()}" if args.limit else f"failover_{utc_stamp()}_seed{args.seed}")
    run_dir.mkdir(parents=True)
    atomic_json(run_dir / "environment.json", {
        "protocol": "EC499tests/V4_PROTOCOL.md amendment 6", "seed": args.seed, "n_conditions": len(conds),
        "limit": args.limit, "created_utc": utc_stamp(), "kernel": os.uname().release,
        "ovs": command_version(["ovs-vsctl", "--version"]), "iperf": command_version(["iperf", "-v"]),
        "routing_module_sha256": sha256_file(BASE_DIR / "controller" / "routing_module.py"),
        "main_controller_sha256": sha256_file(BASE_DIR / "controller" / "main_controller.py"),
        "model_sha256": sha256_file(MODEL), "conditions": conds,
    })
    results = []
    for i, c in enumerate(conds, 1):
        r = run_trial(run_dir, i, c, cc, args.of_port, args.rest_port)
        results.append(r)
        print(f"[{i:03d}/{len(conds)}] ff={c['ff']} cut={c['cut']} {c['protocol']}{' late' if c['secondary'] else ''}: "
              f"{r['status']} interruption={r.get('interruption_s')} recovered={r.get('recovered')}", flush=True)
        atomic_json(run_dir / "summary.json", {"trials": results})
    print(f"Run directory: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
