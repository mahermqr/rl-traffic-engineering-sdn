"""Live (Mininet) versions of the dashboard's buttons: real link changes and real iperf traffic.

Talks to topology/mininet_control.py, which runs inside the Mininet process."""
import json
import os
import urllib.error
import urllib.request

URL = f"http://127.0.0.1:{os.environ.get('SDN_MININET_CONTROL_PORT', '6699')}"
NO_LINK = ("Mininet's control channel is not reachable. Start the network with topology/mininet_topo.py "
           "(or ./run_live.sh).")
NOT_LIVE = {
    'controller_fail': 'Only one controller runs in live mode, so there is no standby to fail over to. Use simulation mode or ./run_ha_test.sh.',
    'controller_recover': 'Only one controller runs in live mode.',
    'switch_topology': 'The network is fixed while Mininet runs. Restart with the other topology to change it.',
    'link_degrade': 'Slowing a link down is only available in simulation mode.',
    'wcmp': 'Weighted multipath is only available in simulation mode.',
    'driver_pause': 'There is no automatic traffic driver in live mode.',
}


class LiveError(Exception):
    pass


def call(path, data=None):
    req = urllib.request.Request(URL + path, method='GET' if data is None else 'POST',
                                 data=None if data is None else json.dumps(data).encode(),
                                 headers={'Content-Type': 'application/json', 'X-EC499-Control': '1'})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        raise LiveError(json.loads(exc.read() or b'{}').get('error', str(exc)))
    except (urllib.error.URLError, OSError):
        raise LiveError(NO_LINK)


def _arg(body, query, name, default=None):
    v = body.get(name)
    return v if v is not None else query.get(name, [default])[0]


def _free_pair(sm, hosts, a, b):
    """Hosts on switches a and b, preferring a pair that has no active flow (rules are per address pair)."""
    A, B = ([h for h in hosts if h['switch'] == s] for s in (a, b))
    busy = {(r['src_ip'], r['dst_ip']) for r in sm.get_live_flow_records()}
    pairs = [(x, y) for x in A for y in B]
    return next((p for p in pairs if (p[0]['ip'], p[1]['ip']) not in busy), pairs[0] if pairs else None)


def _pair_over_link(sm, routing, hosts, u, v):
    """A host pair whose next flow the running policy would send over link u-v, or None."""
    switches = sorted({h['switch'] for h in hosts})
    busy = {(r['src_ip'], r['dst_ip']) for r in sm.get_live_flow_records()}
    for a in switches:
        for b in switches:
            if a == b:
                continue
            cands = sm.get_candidate_paths(a, b, k=4)
            d = routing._decide(a, b, cands, sm.traffic_flow_rate_mbps) if cands else {}
            p = d.get('path') or []
            if any({x, y} == {u, v} for x, y in zip(p, p[1:])):
                pair = _free_pair(sm, hosts, a, b)
                if pair and (pair[0]['ip'], pair[1]['ip']) not in busy:
                    return pair, p
    return None


def handle(action, body, query, sm, routing):
    """Run one dashboard action on the live network; returns the JSON reply."""
    if action in NOT_LIVE:
        raise LiveError(NOT_LIVE[action])
    name = lambda p: ' → '.join(f's{n}' for n in p)  # noqa: E731

    if action == 'link_fail':
        u, v = _arg(body, query, 'u'), _arg(body, query, 'v')
        if u is None or v is None:
            up = sorted({tuple(sorted(e)) for e in sm.graph.edges()})
            if not up:
                raise LiveError('No link is up.')
            u, v = up[0]
        call('/link', {'u': int(u), 'v': int(v), 'up': False})
        return _ok(f'Link s{u} ↔ s{v} is down in Mininet; the controller moves its flows.')
    if action == 'link_restore':
        call('/restore', {})
        return _ok('All links are up in Mininet.')
    if action == 'clear_flows':
        stopped = call('/clear', {})['stopped']
        routing.forget_flows_requested = True
        return _ok(f'Stopped {stopped} iperf processes in Mininet.')
    if action == 'reset':
        call('/restore', {})
        call('/clear', {})
        routing.forget_flows_requested = True      # the next flow gets a fresh decision
        return _ok('Normal operation: all links up, test traffic stopped.')

    hosts = call('/status')['hosts']
    if action == 'apply_flow':
        src, dst = int(_arg(body, query, 'src', 4)), int(_arg(body, query, 'dst', 7))
        mbps, sec = float(_arg(body, query, 'demand', 25)), float(_arg(body, query, 'duration', 60))
        if str(_arg(body, query, 'direct', '0')).lower() in ('1', 'true'):
            found = _pair_over_link(sm, routing, hosts, src, dst)
            if not found:
                raise LiveError(f'No free host pair is routed over s{src} ↔ s{dst} right now, so traffic cannot be forced onto it.')
            (a, b), path = found
            call('/flow', {'src': a['name'], 'dst': b['name'], 'mbps': mbps, 'seconds': sec})
            return _ok(f"Started {mbps:g} Mbps from {a['name']} to {b['name']}; first decision expected: {name(path)}.")
        pair = _free_pair(sm, hosts, src, dst)
        if not pair:
            edge = ', '.join(f's{s}' for s in sorted({h['switch'] for h in hosts}))
            raise LiveError(f'Both switches need a host. Switches with hosts: {edge}.')
        a, b = pair
        call('/flow', {'src': a['name'], 'dst': b['name'], 'mbps': mbps, 'seconds': sec})
        return _ok(f"Started {mbps:g} Mbps from {a['name']} (s{src}) to {b['name']} (s{dst}) for {sec:g} s.")
    if action in ('core_jamming', 'traffic_burst', 'inject_burst'):
        n = len(hosts) // 2
        for i in range(n):
            call('/flow', {'src': hosts[i]['name'], 'dst': hosts[-1 - i]['name'], 'mbps': 35, 'seconds': 60})
        return _ok(f'Heavy traffic: {n} flows of 35 Mbps between the two sides of the network for 60 s.')
    raise LiveError('This action is only available in simulation mode.')


def _ok(message):
    return {'status': 'success', 'message': message, 'active_scenario': message}
