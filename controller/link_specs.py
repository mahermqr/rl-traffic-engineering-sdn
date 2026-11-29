"""
Known physical link parameters for live (Mininet / OpenFlow) operation.

LLDP discovery only reveals that two switch ports are connected; it does not
reveal the link's bandwidth or propagation delay.  Without this file the
controller assumes ``SDN_DEFAULT_CAPACITY`` / ``SDN_DEFAULT_DELAY`` for every
link, so the D3QN capacity, projected-load and delay features (and LLR's
utilisation) are computed against the wrong link sizes.

``SDN_LINK_SPEC_FILE`` points to a JSON list of
``{"src": dpid, "dst": dpid, "capacity_mbps": float, "delay_ms": float}``.
Each entry applies to both directions unless the reverse direction is listed.
"""

import json
import os
import re


def parse_delay_ms(value, default=None):
    """Convert Mininet delay strings ('2ms', '1.5ms', '300us', '0.01s') to milliseconds."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    match = re.fullmatch(r'\s*([0-9]*\.?[0-9]+)\s*(us|ms|s)?\s*', str(value))
    if not match:
        return default
    number, unit = float(match.group(1)), (match.group(2) or 'ms')
    return number * {'us': 1e-3, 'ms': 1.0, 's': 1e3}[unit]


def load_link_specs(path=None):
    """Return {(src_dpid, dst_dpid): (capacity_mbps, delay_ms)}; empty when no file is configured."""
    path = path or os.environ.get('SDN_LINK_SPEC_FILE', '')
    if not path or not os.path.isfile(path):
        return {}
    with open(path, encoding='utf-8') as handle:
        entries = json.load(handle)
    specs = {}
    for entry in entries:
        src, dst = int(entry['src']), int(entry['dst'])
        value = (float(entry['capacity_mbps']), float(entry['delay_ms']))
        specs[(src, dst)] = value
        specs.setdefault((dst, src), value)
    return specs


def mininet_link_specs(topo):
    """Extract inter-switch link specs from a Mininet ``Topo`` (switch-to-switch links only)."""
    switches = set(topo.switches())
    entries = []
    for a, b, info in topo.links(withInfo=True):
        if a not in switches or b not in switches:
            continue
        dpid_a = int(topo.nodeInfo(a)['dpid'], 16)
        dpid_b = int(topo.nodeInfo(b)['dpid'], 16)
        entries.append({
            'src': dpid_a, 'dst': dpid_b,
            'capacity_mbps': float(info.get('bw', 100.0)),
            'delay_ms': parse_delay_ms(info.get('delay'), 0.0),
        })
    return entries
