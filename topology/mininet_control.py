"""Local control channel of a running Mininet network, used by the dashboard's buttons in live mode.

Runs inside the Mininet process (which is root), listens on 127.0.0.1 only and accepts a fixed set of operations
with validated numbers; it never runs text received from the client.

    GET  /status                                   hosts (name, ip, switch), links that are down, running flows
    POST /link   {"u": 5, "v": 7, "up": false}     take a switch-to-switch link down or up
    POST /restore                                  bring every link up
    POST /flow   {"src": "h4", "dst": "h8", "mbps": 20, "seconds": 60}     start a UDP iperf flow
    POST /clear                                    stop every iperf process of the emulated hosts
"""
import json
import os
import signal
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DEFAULT_PORT = int(os.environ.get('SDN_MININET_CONTROL_PORT', '6699'))


class MininetControl:
    def __init__(self, net):
        self.net = net
        self.lock = threading.Lock()
        self.down = set()
        self.next_port = 7000
        self.flows = []
        self.dpid = {sw.name: int(sw.dpid, 16) for sw in net.switches}
        self.links = {}
        for link in net.links:
            a, b = link.intf1.node.name, link.intf2.node.name
            if a in self.dpid and b in self.dpid:
                self.links[frozenset((self.dpid[a], self.dpid[b]))] = (link.intf1.name, link.intf2.name)
        self.hosts = {}
        for link in net.links:
            for h, s in ((link.intf1.node, link.intf2.node), (link.intf2.node, link.intf1.node)):
                if h.name not in self.dpid and s.name in self.dpid:
                    self.hosts[h.name] = {'name': h.name, 'ip': h.IP(), 'switch': self.dpid[s.name]}

    def set_link(self, u, v, up):
        key = frozenset((int(u), int(v)))
        if key not in self.links:
            raise ValueError(f'no link between s{u} and s{v}')
        with self.lock:
            for intf in self.links[key]:       # switch ports live in the root namespace
                subprocess.run(['ip', 'link', 'set', 'dev', intf, 'up' if up else 'down'], check=True, timeout=5)
            (self.down.discard if up else self.down.add)(key)

    def restore(self):
        for key in list(self.down):
            self.set_link(*key, True)

    def start_flow(self, src, dst, mbps, seconds):
        if src not in self.hosts or dst not in self.hosts or src == dst:
            raise ValueError('src and dst must be two different hosts')
        mbps, seconds = float(mbps), int(float(seconds))
        if not (0.1 <= mbps <= 200 and 1 <= seconds <= 600):
            raise ValueError('mbps must be 0.1-200 and seconds 1-600')
        with self.lock:
            self.next_port = 7000 if self.next_port > 7900 else self.next_port + 1
            port = str(self.next_port)
            quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            server = self.net.get(dst).popen(['iperf', '-s', '-u', '-p', port], **quiet)
            # The receiver greets the sender first: the controller learns a host's switch only when it sends a packet.
            self.net.get(dst).popen(['ping', '-c', '3', '-i', '0.3', '-W', '1', self.hosts[src]['ip']], **quiet)
            client = self.net.get(src).popen(['sh', '-c', f'sleep 1.5; exec iperf -c {self.hosts[dst]["ip"]} -u -p {port} '
                                              f'-b {mbps:g}M -t {seconds}'], **quiet)
            self.flows.append({'src': src, 'dst': dst, 'mbps': mbps, 'client': client, 'server': server})
        self._reap()

    def _reap(self):
        keep = []
        for f in self.flows:
            if f['client'].poll() is None:
                keep.append(f)
            elif f['server'].poll() is None:
                f['server'].terminate()
        self.flows = keep

    def clear(self):
        """Stop iperf in the hosts' own network namespaces only, never elsewhere on the machine."""
        spaces = {os.readlink(f'/proc/{self.net.get(h).pid}/ns/net') for h in self.hosts}
        stopped = 0
        for pid in filter(str.isdigit, os.listdir('/proc')):
            try:
                with open(f'/proc/{pid}/comm') as f:
                    if f.read().strip() != 'iperf' or os.readlink(f'/proc/{pid}/ns/net') not in spaces:
                        continue
                os.kill(int(pid), signal.SIGKILL)
                stopped += 1
            except (OSError, ValueError):
                continue
        self._reap()
        return stopped

    def status(self):
        self._reap()
        return {'hosts': sorted(self.hosts.values(), key=lambda h: (h['switch'], h['name'])),
                'down': [sorted(k) for k in self.down],
                'flows': [{k: f[k] for k in ('src', 'dst', 'mbps')} for f in self.flows]}


def start(net, port=DEFAULT_PORT):
    ctl = MininetControl(net)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send(200, ctl.status()) if self.path == '/status' else self._send(404, {'error': 'unknown'})

        def do_POST(self):
            # A web page cannot send this header to another origin without permission, so browsers cannot drive this.
            if self.headers.get('X-EC499-Control') != '1':
                return self._send(403, {'error': 'forbidden'})
            try:
                n = min(int(self.headers.get('Content-Length') or 0), 4096)
                d = json.loads(self.rfile.read(n) or b'{}')
                if self.path == '/link':
                    ctl.set_link(d['u'], d['v'], bool(d['up']))
                elif self.path == '/restore':
                    ctl.restore()
                elif self.path == '/flow':
                    ctl.start_flow(d['src'], d['dst'], d['mbps'], d.get('seconds', 60))
                elif self.path == '/clear':
                    return self._send(200, {'ok': True, 'stopped': ctl.clear()})
                else:
                    return self._send(404, {'error': 'unknown'})
                self._send(200, {'ok': True})
            except (KeyError, TypeError, ValueError) as exc:
                self._send(400, {'error': str(exc)})
            except Exception as exc:
                self._send(500, {'error': f'{type(exc).__name__}: {exc}'})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', int(port)), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return ctl, server
